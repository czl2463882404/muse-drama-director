"""实拍抽样、逐拍复核、局部补拍和已审尾帧绑定。无网络调用。"""
import argparse
from bisect import bisect_left
import re
import json
from pathlib import Path
import subprocess
from adaptation import inside
from fieldspec import fields, require, load_plan, words
from ledger import fingerprint, file_hash
from review import frame_times, probe, run
from story import compile_plan, read_episode

CHECKS={"actor":"人数与面貌","outfit":"服装与左右侧","object":"物件、标记和数量",
        "hand":"持有者与抓握","mouth":"声源与口型","axis":"视线与轴线","cut":"动作连续与切点"}
REPAIR={"actor":"重绑定妆图，保留原机位","outfit":"核对服装版及饰品侧别",
        "object":"从破损前的稳定图重建，核对每个编号","hand":"接稳后才松手，核对拇指和承重手",
        "mouth":"单独检查发声者和听者，必要时只补发声拍","axis":"恢复原轴侧或补过轴依据",
        "cut":"优先收紧剪辑入出点，去掉重复动作"}


def save(path,data):
    with path.open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)


def signature(c):
    files=[(f["name"],file_hash(Path(f["path"])) if Path(f["path"]).is_file() else None) for f in c["files"]]
    return fingerprint([c["request"],c["times"],c["design"]["leave"],c["clip"],files])


def find(path,key):
    p=read_episode(path)
    clips=compile_plan(p,path.resolve().parent)
    i=next((i for i,c in enumerate(clips) if c["id"]==key),None)
    require(i is not None,"未知片段 "+key)
    return p,clips,i


def pixels(meta, numbers, output=None):
    select="select="+"+".join(f"eq(n\\,{i})" for i in numbers)
    cmd=["ffmpeg","-nostdin","-v","error","-xerror","-n","-i",meta["path"],"-map",
         f"0:{meta['index']}","-an","-vf"]
    if output:
        run(cmd+[select,"-fps_mode","passthrough","-frames:v",str(len(numbers)),output])
        return
    p=subprocess.run(cmd+[select+",scale=48:48:flags=area,format=gray","-fps_mode","passthrough",
                         "-f","rawvideo","pipe:1"],capture_output=True)
    size=48*48
    require(p.returncode==0 and len(p.stdout)==size*len(numbers),"抽样解码不完整")
    return [p.stdout[j:j+size] for j in range(0,len(p.stdout),size)]



def seam_regions(image,video,regions):
    # 比较已经锁定构图的首帧。只比较像素，不推断物体语义。
    require(isinstance(regions,dict) and regions,"需要同构图区域")
    frames=[]
    for path in (image,video):
        res=subprocess.run(["ffmpeg","-v","error","-nostdin","-i",str(path.resolve()),"-map","0:v:0",
                            "-vf","scale=256:256:flags=area,format=rgb24","-frames:v","1","-f","rawvideo","pipe:1"],
                           capture_output=True)
        require(res.returncode==0 and len(res.stdout)==256*256*3,"接点画面读取失败")
        frames.append(res.stdout)
    values=[]
    for key,box in regions.items():
        words(key,"比较区")
        require(isinstance(box,list) and len(box)==4 and all(type(v) in (float,int) and 0<=v<=1 for v in box),
                "比较区需归一化左上、右下坐标")
        x,y,X,Y=[round(v*256) for v in box]
        require(X-x>=3 and Y-y>=3,"比较区尺寸无效")
        delta=[]
        for j in range(y,Y):
            l,h=(256*j+x)*3,(256*j+X)*3
            delta.extend(abs(a-b) for a,b in zip(frames[0][l:h],frames[1][l:h]))
        avg=sum(delta)/len(delta)
        values.append(dict(region=key,box=box,mean_rgb_delta=round(avg,2),flag=avg>14))
    return values


def audit(plan,clip,video,out,regions=None):
    p,clips,i=find(plan,clip)
    c=clips[i]
    meta=probe(video)
    times=frame_times(meta)
    require(not meta["rotation"],"先校正视频旋转")
    ratio=list(map(int,c["ratio"].split(":")))
    require(meta["width"]*ratio[1]==meta["height"]*ratio[0],"实片画幅不符")
    duration=meta["seconds"]
    require(abs(duration-c["duration"])<=max(1,.1*c["duration"]),"时长差异过大，先校准实拍段")
    comparison=[]
    match=c["clip"].get("match")
    require(not regions or match,"指定比较区前须先绑定实际接点")
    if match:
        image=next(Path(f["path"]) for f in c["files"] if f["name"]==match["frame"])
        comparison=seam_regions(image,video,load_plan(regions) if regions else {"全画面":[0,0,1,1]})
    groups=[]
    for n,(left,right) in enumerate(c["times"]):
        a,b=[bisect_left(times,t*duration/c["duration"]) for t in (left,right)]
        if n==len(c["times"])-1:
            b=len(times)
        require(a<b,"某拍无可用画面，先校准时间")
        groups.append(sorted({a, (a+b-1)//2,b-1, min(b-1,a+1),max(a,b-2)}))
    ids=sorted({t for group in groups for t in group})
    samples=pixels(meta,ids)
    out.mkdir(parents=True,exist_ok=False)
    pixels(meta,ids,out/"frame-%04d.png")
    frames={}
    for j,(index,values) in enumerate(zip(ids,samples),1):
        name=f"frame-{j:04d}.png"
        avg=sum(values)/len(values)
        change=None if j==1 else round(sum(abs(a-b) for a,b in zip(values,samples[j-2]))/len(values),2)
        flags=[]
        if index==0:
            flags.extend(x["region"]+" 接点变化大" for x in comparison if x["flag"])
        if avg<8 or avg>247:
            flags.append("极暗或极亮")
        if max(values)-min(values)<12:
            flags.append("近纯色")
        if change is not None and change>48:
            flags.append("与上个样本差异大，核对是否切镜")
        frames[index]=dict(image=name,frame=index,at=times[index],luma=round(avg,2),delta=change,flags=flags)
    rows=[]
    for n,group in enumerate(groups):
        beat=c["clip"]["beats"][n]
        required=["cut"]
        if beat.get("speaker"):
            required.append("mouth")
            if not beat.get("offscreen"):
                required.extend(["actor","outfit"])
        anchors={}
        prop=False
        for name in beat.get("visible_refs",c["clip"].get("refs",[])):
            if beat.get("offscreen") and name==beat.get("speaker"):
                continue
            key=c["clip"].get("wardrobe",{}).get(name,name)
            asset=p["assets"][key]
            if asset.get("anchors"):
                anchors[key]=asset["anchors"]
                prop |= asset["role"]=="prop"
        if beat.get("focus") or prop:
            required.append("object")
        if any("parts" in p["states"][k] for k in beat.get("focus",{})):
            required.append("hand")
        rows.append(dict(beat=n+1,required=required,anchors=anchors,acting=beat.get("acting"),start=times[group[0]],end=times[group[-1]+1] if group[-1]+1<len(times) else duration,
                         shot=beat["shot"],speaker=beat.get("speaker"),line=beat.get("line"),
                         offscreen=beat.get("offscreen",False),focus=beat.get("focus",{}),changes=beat.get("changes",{}),
                         directions=c["design"]["beats"][n]["labels"],frames=[frames[t] for t in group]))
    report=dict(version="3.4",clip=clip,video=file_hash(video),signature=signature(c),seconds=duration,
                frames=len(times),comparison=comparison,has_audio=bool(meta["audio"]),rows=rows,checks=CHECKS)
    report["token"]=fingerprint(report)
    save(out/"audit.json",report)
    template=Path(__file__).resolve().parents[1]/"assets"/"review34.html"
    payload=json.dumps(report,ensure_ascii=False).replace("<",r"\u003c")
    (out/"复核.html").write_text(template.read_text(encoding="utf8").replace("%%DATA%%",payload),encoding="utf8")
    return dict(clip=clip,frames=len(ids),state="待复核",page=str(out/"复核.html"))


def assess(report,answers):
    require(report.get("token")==fingerprint({k:v for k,v in report.items() if k!="token"}),"质检底稿已变更")
    require(report["version"]=="3.4" and isinstance(report["rows"],list) and report["rows"],"无有效抽样")
    valid=isinstance(answers,dict) and answers.get("token")==report["token"] and not answers.get("error")
    rows=answers.get("rows") if valid else None
    valid=isinstance(rows,list) and len(rows)==len(report["rows"])
    issues=[]
    for i,source in enumerate(report["rows"]):
        row=rows[i] if valid else None
        bad=[]
        if not isinstance(row,dict) or row.get("beat")!=i+1 or row.get("error"):
            row={}
        checks=row.get("checks")
        pending=not isinstance(checks,dict) or set(checks)!=set(CHECKS)
        if any(x["flags"] for x in source["frames"]) and not (isinstance(row.get("note"),str) and row["note"].strip()):
            pending=True
        for key in CHECKS:
            value=checks.get(key) if isinstance(checks,dict) else None
            needed=key in source["required"]
            if value=="fail":
                bad.append(key)
            elif value!="pass" and (needed or value!="na"):
                pending=True
        if source["speaker"] and not report["has_audio"]:
            bad.append("mouth")
        if bad or pending:
            issues.append(dict(beat=i+1,start=source["start"],end=source["end"],pending=bool(pending),
                               failures=sorted(set(bad)),actions=[REPAIR[k] for k in dict.fromkeys(bad)],note=row.get("note","")))
    state="需修复" if any(x["failures"] for x in issues) else "待复核" if issues else "已复核"
    return dict(clip=report["clip"],state=state,issues=issues,passed=not issues,token=report["token"])


def verdict(audit,answers,out=None):
    try:
        result=assess(load_plan(audit),load_plan(answers))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError) as e:
        result=dict(state="待复核",passed=False,error=str(e))
    if out:
        save(out,result)
    return result


def check_links(clips,root):
    for i,c in enumerate(clips):
        m=c["clip"].get("match")
        if "match" not in c["clip"]:
            continue
        fields(m,"previous video sha256 frame image_hash signature token index", "实帧")
        require(i>0 and clips[i-1]["id"]==m["previous"] and c["mode"]=="new","实帧只接相邻新拍段")
        prev=clips[i-1]
        require(prev["clip"].get("scene") and prev["clip"]["scene"]==c["clip"].get("scene")
                and not c["clip"].get("wardrobe_change"),"实帧接点已跨场或换装，重新选择首帧")
        require(c["clip"]["beats"][0].get("frame")==m["frame"],"首帧绑定已改变")
        shot=next((f for f in c["files"] if f["name"]==m["frame"]),None)
        require(shot and Path(shot["path"]).is_file() and file_hash(Path(shot["path"]))==m["image_hash"],"接点图缺失或已变更")
        src=inside(root,m["video"])
        require(src.is_file() and file_hash(src)==m["sha256"] and signature(prev)==m["signature"],
                "上一段视频、参考或请求已改变，需重新复核")
        require(isinstance(m["token"],str) and re.fullmatch("[0-9a-f]{64}",m["token"]) and type(m["index"]) is int and m["index"]>=0,"复核记录无效")


def bind(plan,clip,video,audit,answers,out):
    root=plan.resolve().parent
    require(out.resolve().parent==root and out.suffix==".json" and not out.exists(),"在原工程另存为新 JSON")
    p,clips,i=find(plan,clip)
    require(i+1<len(clips) and clips[i+1]["mode"]=="new","下段必须是独立新拍")
    nxt=clips[i+1]
    src=inside(root,str(video.resolve()))
    report=load_plan(audit)
    require(verdict(audit,answers)["passed"],"复核未通过，不能接入实帧")
    require(report["clip"]==clip and report["signature"]==signature(clips[i]) and
            report["video"]==file_hash(src),"实拍、参考或分镜与复核记录不符")
    folder=root/"media"
    remake=p.get("production",{}).get("remake",{})
    if remake.get("policy")=="one-to-one":
        pack=load_plan(inside(root,remake["record"]))
        folder=folder/pack["series"]
        require(pack.get("sha256")!=report["video"],"禁止直接使用原片")
    require(folder.resolve()==folder and src.is_relative_to(folder),"实拍请放在本剧 media 目录")
    target=load_plan(plan)
    b=target["clips"][i+1]
    first=b["beats"][0]
    require(b.get("join") not in ("reverse","jump"),"反打或时间跳跃需独立首帧")
    require(not b.get("wardrobe_change"),"换装接点请单独设首帧")
    require("match" not in b and ("frame" not in first or first["frame"]==clips[i]["clip"].get("end_frame")),
            "已有独立首帧，保留原机位")
    require(clips[i]["clip"].get("scene") and b.get("scene")==clips[i]["clip"]["scene"],"跨场不自动接帧")
    n=report["frames"]-1
    name="Tail"+report["token"][:14]
    image=folder/(name+".png")
    require(name not in p["assets"] and not image.exists(),"实帧文件已存在，请使用已绑定工程或独立新版本")
    pixels(probe(src),[n],image)
    try:
        target.setdefault("assets",{})[name]=dict(role="frame",path=image.relative_to(root).as_posix())
        first["frame"]=name
        b["match"]=dict(previous=clip,video=src.relative_to(root).as_posix(),sha256=report["video"],
                        frame=name,image_hash=file_hash(image),signature=report["signature"],token=report["token"],index=n)
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",dir=root,suffix=".json",delete=False) as tmp:
            json.dump(target,tmp,ensure_ascii=False)
        try:
            compile_plan(read_episode(Path(tmp.name)),root)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        save(out,target)
    except Exception:
        image.unlink(missing_ok=True)
        raise
    return dict(clip=nxt["id"],index=n,plan=str(out),submitted=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    for action,args in [("audit","plan clip video"),("verdict","audit answers"),("bind","plan clip video audit answers")]:
        p=sub.add_parser(action)
        if action=="audit":
            p.add_argument("--regions",type=Path)
        for arg in args.split():
            p.add_argument(arg,type=str if arg=="clip" else Path)
        p.add_argument("--out",type=Path,required=True)
    kw=vars(parser.parse_args())
    action=kw.pop("cmd")
    try:
        result=globals()[action](**kw)
        print(json.dumps(result,ensure_ascii=False))
        if action=="verdict" and not result["passed"]:
            raise SystemExit(2)
    except (KeyError,TypeError,ValueError,OSError) as exc:
        parser.error(str(exc))
