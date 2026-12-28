"""Muse 漫剧导演 V4.3，离线拆解、摄影排练和成片验收。"""
import argparse
import json
import math
import re
from pathlib import Path

from fieldspec import load_plan, require
import action41
from world40 import ACTING, CHECKS, PERSON, PROP, STAGE, ledger, performance, segment
from measure40 import digest, faces, frames, issue, palette, scan, track
from sound40 import audit, read_srt
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[1]


def save(p,data):
    Path(p).write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False),"utf8")


def asset(path, out, name):
    import shutil
    target=out/(name+Path(path).suffix.lower())
    require(target.suffix in (".mp4",".webm",".mov"),"验收页使用浏览器可播放的 MP4/WebM/MOV")
    shutil.copyfile(path,target)
    return target.name


def measured(path, cache=None):
    if not cache:
        return scan(path)
    data=load_plan(cache)
    require(data["sha256"]==digest(path) and not data.get("side"),"缓存与素材不符")
    from measure40 import motion
    data["issues"]=motion(data["mad"],data["fps"],data["threshold"])
    return data


def source_shots(meta,rea=None):
    fps=meta["fps"]
    rows=[]
    if rea:
        root=Path(rea)
        card=(root/"VIDEO.md").read_text("utf-8-sig")
        require(meta["sha256"] in card.lower(),"VIDEO.md 片源哈希不符")
        lines=(root/"video/timeline.md").read_text("utf-8-sig").splitlines()
        for line in lines:
            m=re.match(r"^#(\d+) ",line)
            if not m:
                continue
            key=m[1]
            txt=(root/f"video/shots/{key}.md").read_text("utf-8-sig")
            t=re.search(r"time:\s+- ([\d.]+)\s+- ([\d.]+)",txt)
            require(t,"缺少精确逐镜起止")
            rows.append(dict(id=key,start=float(t[1]),end=float(t[2]),auto=line))
        require(int(re.search(r"(?m)^shots: (\d+)",card)[1])==len(rows),"拆镜数不符")
    else:
        for k,(a,b) in enumerate(zip(meta["cuts"],meta["cuts"][1:]+[meta["frames"]]),1):
            rows.append(dict(id=str(k),start=a/fps,end=b/fps,auto="画面突变候选，需复核切点"))
    last=0
    for r in rows:
        require(abs(r["start"]-last)<.6/fps and r["end"]>r["start"],"拆镜时间不连续")
        last=r["end"]
    require(abs(last-meta["duration"])<.6/fps,"拆镜未覆盖全片")
    return rows


def sheet(path,out,name,items,width=160):
    dest=out/"frames"
    dest.mkdir(exist_ok=True)
    for i,x in frames(path,items):
        y=cv2.resize(x,(width,round(width*x.shape[0]/x.shape[1])),interpolation=cv2.INTER_AREA)
        (dest/f"{name}{i}.jpg").write_bytes(cv2.imencode(".jpg",y,[1,91])[1].tobytes())


def frame(meta,time):
    return max(0,min(meta["frames"]-1,round(time*meta["fps"])))


def prepare(cfg,out):
    path=cfg["source"]
    meta=measured(path,cfg.get("source_cache"))
    shots=source_shots(meta,cfg.get("rea"))
    subs=read_srt(cfg.get("original_srt"))
    if meta["audio"]:
        from sound40 import transient, pcm
        hits,_=transient(pcm(path))
        hits=[round(t+meta["audio_offset"],4) for t in hits]
    else:
        hits,env=[],[]
    nums=[]
    for r in shots:
        a,b=r["start"],r["end"]
        r["frames"]=[frame(meta,t) for t in (a,(a+b)/2,b-1/meta["fps"])]
        nums.extend(r["frames"])
        r["speech"]=[s["text"] for s in subs if s["start"]<b and s["end"]>a]
        r["transients"]=[t for t in hits if a<=t<b]
        r["review"]=dict(source="pending",basis="",composition="",camera="",actors={},props={},stage={},
                         action="",acting=dict.fromkeys(ACTING),audio={},story={},enter={},exit={},events=[])
    sheet(path,out,"s",nums)
    return dict(sha256=meta["sha256"],fps=meta["fps"],duration=meta["duration"],automatic=meta["issues"],
                schema=dict(actors=PERSON,props=PROP,stage=STAGE,acting=ACTING,check=CHECKS),shots=shots)


def mapped(anchors,d1,d2):
    pairs=anchors or [[0,0],[d1,d2]]
    require(pairs[0]==[0,0] and abs(pairs[-1][0]-d1)<.03 and abs(pairs[-1][1]-d2)<.03,"映射须覆盖首尾")
    require(np.all(np.diff(np.array(pairs),axis=0)>0),"映射必须双向递增，重排需分场")
    return pairs


def plan(data):
    beats=data["beats"]
    require(beats and beats[0]["start"]==0,"分拍表需要从零开始")
    world,issues=ledger(beats,data.get("initial"))
    extra,_=action41.validate(data,beats)
    issues.extend(extra)
    camera=[]
    unchecked=[]
    if data.get("version")=="4.3" or any("lens" in b for b in beats):
        import camera43
        from story import SIZES
        require(data.get("ratio") is None or data["ratio"] in SIZES,"未知画幅")
        require(type(data.get("camera_examples",False)) is bool,"camera_examples 需要布尔值")
        camera,warnings,unchecked=camera43.review(data)
        issues.extend(warnings)
    grouping=[dict(b) for b in beats]
    if camera:
        for j,card in enumerate(camera):
            if j and card and card["lens"]["link"]=="continue":
                grouping[j-1]["hold"]=True
    chunks=segment(grouping)
    for c in chunks:
        lines=[]
        for k in c["beats"]:
            b=beats[k]
            acting=performance(b.get("acting",{}))
            instruction=camera[k]["direction"] if camera and camera[k] else ""
            text=" ".join(str(v) for v in [b.get("shot"),instruction,acting,b.get("blocking"),action41.directions(b),b.get("sound")] if v)
            lines.append(f'{b["start"]-c["start"]:.2f}–{b["end"]-c["start"]:.2f}s {text}')
        c["direction"]=lines
    pending=[i for i,b in enumerate(beats) if b.get("source") not in ("human","visual","script")
             or not b.get("basis") or not b.get("shot") or b.get("verified") is not True
             or (b.get("source")=="visual" and not b.get("evidence"))]
    pending=sorted(set(pending+unchecked))
    return dict(world=world,issues=issues,segments=chunks,pending=pending,camera=camera,
                ready=not (issues or pending or any(c["review"] for c in chunks)),submitted=False)


def reflow(clips,beats,chunks):
    """只重排独立新拍。已有来源、绑定、剧情编号的项目交给原编译器。"""
    safe={"id","scene","refs","beats","goal","check","casebook","join"}
    require(all(set(c)<=safe and c.get("join","auto") in ("auto","reverse") for c in clips),
            "已有实帧、换场或状态绑定，禁止自动重排")
    byid={c["id"]:c for c in clips}
    output=[]
    for j,chunk in enumerate(chunks,1):
        seq=[beats[i] for i in chunk["beats"]]
        originals=[byid[b["bind"][0]] for b in seq]
        c=originals[0]
        require(all({k:v for k,v in other.items() if k not in ("id","beats","join")}==
                    {k:v for k,v in c.items() if k not in ("id","beats","join")} for other in originals),
                "参考资产、调度、场景不一致，给边界加 new_scene")
        rows=[]
        for i,row in enumerate(seq):
            key,n=row["bind"]
            old=byid[key]
            beat=dict(old["beats"][n-1],end=round(row["end"]-chunk["start"],5))
            if i==0:
                beat.pop("cut",None)
            elif n==1:
                require(old.get("join")!="reverse","反打必须标记 reverse")
                beat["cut"]=True
            rows.append(beat)
        rows[-1]["end"]=chunk["seconds"]
        if chunk["handle"]:
            rows[-1]["hold_reason"]=f"尾部另留 {chunk['handle']:.3f} 秒供剪辑，不延长动作"
        join="reverse" if seq[0].get("reverse") else "action" if seq[0].get("continue_action") else "auto"
        output.append(dict(c,id=f"V{j:03}",beats=rows,join=join))
    return output


def compile_episode(data,episode,target):
    """应用审阅过的逐拍表演指令，不更改旧稿和已经审批的时间轴。"""
    from story import compile_plan
    result=plan(data)
    require(episode is not None,"compile 需要 --episode")
    require(result["ready"],"先处理状态冲突、动作超长和未审条目")
    raw=load_plan(episode)
    require(target.suffix.lower()==".json" and target.resolve().parent==episode.resolve().parent and not target.exists(),"在原稿旁另存新文件")
    require(data.get("episode_sha256")==digest(episode),"原稿已变，请重新绑定")
    items=[(c["id"],i,b) for c in raw["clips"] for i,b in enumerate(c["beats"],1)]
    require(len(items)==len(data["beats"]),"分拍数不同")
    cursor=0
    original={c["id"]:c for c in raw["clips"]}
    if result["camera"]:
        from story import read_episode
        resolved=read_episode(episode)
        require(data.get("ratio",resolved.get("ratio"))==resolved.get("ratio"),"摄影画幅与项目不符")
    for idx,((key,i,b),row) in enumerate(zip(items,data["beats"])):
        if result["camera"] or data.get("version") in ("4.1","4.2","4.3"):
            require(row.get("line","")==b.get("line",""),"审阅表与原稿对白不符，请重新核对后果")
        if i==1:
            base=cursor
        require(row["bind"]==[key,i] and abs(base+b["end"]-row["end"])<.001
                and abs(cursor-row["start"])<.001 and b["shot"]==row["shot"],"原稿与分拍不匹配")
        cursor=row["end"]
        if result["camera"]:
            c=original[key]
            card=result["camera"][idx]
            lens=card["lens"]
            require(c.get("mode")!="previs","预演已指定摄影路径，请在预演中调整")
            require(not b.get("craft",{}).get("move"),"原稿已含 craft.move，请先统一主运镜")
            if i>1:
                require(bool(b.get("cut"))==(lens["link"] in ("cut","reverse","scene","bridge")),
                        "摄影切点与同段原稿不一致，请核对 cut")
            if i==1 and c.get("join") in ("action","reverse"):
                require(lens["link"]=={"action":"continue","reverse":"reverse"}[c["join"]],"续拍或反打与原稿不符")
            require(set(lens.get("anchors",[]))<=set(c.get("refs",[])), "摄影参考图未绑定到本段 refs")
            for purpose,name in lens.get("references",{}).items():
                allowed={"front":("character","face"),"profile":("character","face"),
                         "wardrobe":("character","style"),"place":("place",),"detail":("prop","style")}
                require(resolved["assets"].get(name,{}).get("role") in allowed[purpose],"摄影参考用途不符 "+purpose)
            old=b.get("camera","")
            require(row.get("original_camera","")==old, "原机位记录与剧本不一致")
            if lens.get("replace_camera") is True:
                old=""
            b["opening_camera"]=" ".join(filter(None,[old,card["opening"]]))
            b["camera"]=" ".join(filter(None,[old,card["direction"]]))
        cues=" ".join(filter(None,[b.get("acting"),performance(row.get("acting",{})),row.get("blocking"),action41.directions(row)]))
        if cues:
            b["acting"]=cues
        if row.get("sound"):
            b["fx"]=" ".join(filter(None,[b.get("fx"),row["sound"]]))
    from story import read_episode
    # 共享设定根据剧本所在目录解析。编译器会展开首帧，绝不将展开结果写回原稿。
    if data.get("reflow"):
        require(not raw.get("production",{}).get("remake"),"一对一旧工程保留原事件绑定，用分段单重排草稿后再编译")
        raw["clips"]=reflow(raw["clips"],data["beats"],result["segments"])
    with target.open("x",encoding="utf8") as f:
        json.dump(raw,f,ensure_ascii=False,indent=2)
    try:
        compile_plan(read_episode(target),target.resolve().parent)
    except Exception:
        target.unlink()
        raise


def report(cfg,out):
    src=prepare(cfg,out)
    if cfg.get("source_review"):
        marked=load_plan(cfg["source_review"])
        require(marked["sha256"]==src["sha256"],"原片复核与素材不匹配")
        require([(r["id"],r["start"],r["end"]) for r in src["shots"]]==
                [(r["id"],r["start"],r["end"]) for r in marked["shots"]],"原片切点已变")
        for r,old in zip(src["shots"],marked["shots"]):
            r["review"].update(old["review"])
    path=cfg["film"]
    m=measured(path,cfg.get("cache"))
    fps,dur=m["fps"],m["duration"]
    mapping=mapped(cfg.get("map"),src["duration"],dur)
    snd,errs=audit(path,m,cfg)
    issues=m["issues"]+errs
    motion_results=[]
    camera_results=[]
    if cfg.get("camera_checks"):
        from inspect43 import inspect
        camera_results,alerts=inspect(path,m,cfg["camera_checks"])
        issues.extend(alerts)
    if cfg.get("motion_pairs"):
        from director42 import additions
        motion_results,motion_flags=additions(cfg,cfg["source"],path)
        issues.extend(motion_flags)
    annotations=cfg.get("observations",[])
    world,rules=ledger(annotations,cfg.get("initial"))
    issues.extend(rules)
    extra,traces=action41.validate(cfg,annotations,m,snd["subtitles"])
    issues.extend(extra)
    from geometry41 import checks
    measurements,signals=checks(path,m,cfg)
    issues.extend(signals)
    for note in cfg.get("notes",[]):
        require(note["source"] in ("视觉复核","人工复核","听辨复核","制作记录"),"标注必须区分来源")
        issues.append(issue(**note))
    colors,alerts=palette(path,cfg.get("colors",[]),fps)
    issues.extend(alerts)
    face_rows=[]
    if cfg.get("faces"):
        face_rows,alerts=faces(path,cfg["faces"],fps)
        issues.extend(alerts)
    tracks=[]
    for spec in cfg.get("tracks",[]):
        traj,reason=track(path,spec,fps,m["cuts"])
        tracks.append(dict(**spec,points=traj,status=reason))
        if reason!="完成":
            issues.append(issue("跟踪中断",spec["start"],spec["end"],spec["id"]+" "+reason,"检查遮挡和切点后重新选区",confidence="低"))
        for a,b in zip(traj,traj[1:]):
            if math.dist(a[1:3],b[1:3])>spec.get("jump",.12):
                issues.append(issue("轨迹跳移",a[0]/fps,(b[0]+1)/fps,spec["id"],"排除甩镜和跟踪丢点",confidence="低"))
    expected=cfg.get("story",[])
    previous=-1
    for ev in expected:
        if ev.get("actual") is None or ev["actual"]<previous or ev["actual"]>=dur or ev["actual"]<ev.get("not_before",0) or ev["actual"]>ev.get("not_after",dur):
            issues.append(issue("剧情缺失或次序",ev["start"],ev["end"],ev["name"],"按原片信息揭示顺序补镜",source="事件对照"))
        else:
            previous=ev["actual"]
    for e in issues:
        require(0<=e["start"]<e["end"]<=dur+.05,"异常时间越界 "+str(e))
        e["in"]=int(e["start"]*fps+1e-6)
        e["out"]=min(m["frames"],math.ceil(e["end"]*fps-1e-6))
        e["images"]=[frame(m,t) for t in e.get("evidence") or
                     [e["start"],(e["start"]+e["end"])/2,e["end"]-1/fps]]
    issues.sort(key=lambda e:e["start"])
    nums=set(i for e in issues for i in e["images"])
    protected=set()
    for check in camera_results:
        protected.update(check["evidence"])
    for trace in traces:
        protected.update(trace["frames"])
    nums.update(protected)
    for row in annotations:
        protected.update(n for n in row.get("occlusion",{}).get("verified_frames",[]) if type(n)==int and 0<=n<m["frames"])
        nums.update(protected)
        for effect in row.get("consequences",[]):
            if type(effect.get("frame"))==int and 0<=effect["frame"]<m["frames"]:
                nums.add(effect["frame"])
                protected.add(effect["frame"])
    x,y=np.array(mapping).T
    for r in src["shots"]:
        a,b=[float(np.interp(r[k],x,y)) for k in ("start","end")]
        r["target"]=[a,b]
        r["filmFrames"]=[frame(m,t) for t in (a,(a+b)/2,max(a,b-1/fps))]
        nums.update(r["filmFrames"])
        r["comparison"]=[row for row in world if row["start"]<b and row["end"]>a]
        r["world_in"]=next((row["after"] for row in reversed(world) if row["end"]<=a),cfg.get("initial",{}))
        r["world_out"]=next((row["after"] for row in reversed(world) if row["end"]<=b),r["world_in"])
        for row in r["comparison"]:
            if row["start"]<=a<row["end"]:
                r["world_in"]=row["before"]
            if row["start"]<b<row["end"]:
                r["world_out"]=row["before"]
        r["lines"]=[dict(s,back=cfg.get("back",{}).get(s["text"],"待回译")) for s in snd["subtitles"]
                    if s["start"]<b and s["end"]>a]
        if r["id"] in cfg.get("reviews",{}):
            r["review"].update(cfg["reviews"][r["id"]])
        r["risk"]=[e["code"] for e in issues if e["start"]<b and e["end"]>a]
    real=[]
    boundaries=sorted(set(m["cuts"]+[frame(m,r["start"]) for r in world]+[m["frames"]]))
    for start,end in zip(boundaries,boundaries[1:]):
        current=[r for r in world if r["start"]<end/fps and r["end"]>start/fps]
        initial=next((r["after"] for r in reversed(world) if r["end"]<=start/fps),cfg.get("initial",{}))
        incoming=current[0]["before"] if current else initial
        outgoing=next((r["after"] for r in reversed(current) if r["end"]<=end/fps+.001),incoming)
        sample=[start,(start+end)//2,end-1]
        nums.update(sample)
        real.append(dict(start=start/fps,end=end/fps,frames=sample,before=incoming,after=outgoing,
                         action=[r["action"] for r in current if "action" in r],checks=CHECKS,verified=False))
    sheet(path,out,"t",nums,216)
    fixes=[]
    for i,f in enumerate(cfg.get("fixes",[])):
        fixes.append(dict(f,path=asset(f["path"],out,f"fix{i}")))
    hashes={str(n):digest(out/"frames"/f"t{n}.jpg") for n in sorted(protected)}
    data=dict(version="4.3",camera_checks=camera_results,motion_pairs=motion_results,contacts=traces,measurements=measurements,evidence_hashes=hashes,title=cfg.get("title",Path(path).stem),source=asset(cfg["source"],out,"source"),
              film=asset(path,out,"film"),original=src,meta=m,map=mapping,audio=snd,issues=issues,story=expected,
              film_shots=real,colors=colors,faces=face_rows,tracks=tracks,fixes=fixes,world=world,checks=CHECKS,
              segments=plan(cfg["production"]) if cfg.get("production") else None)
    save(out/"report.json",data)
    save(out/"sound.json",snd)
    data["revision"]=digest(out/"report.json")
    html=(ROOT/"assets/compare40.html").read_text("utf8")
    (out/"index.html").write_text(html.replace("__PAYLOAD__",json.dumps(data,ensure_ascii=False,allow_nan=False)
                                              .replace("<","\\u003c")),"utf8")
    return len(issues)


def review(folder,answers):
    require(folder is not None,"review 需要 --folder")
    report=load_plan(folder/"report.json")
    require(answers["revision"]==digest(folder/"report.json"),"报告已变，需重新复核")
    for key,meta in (("film","meta"),("source","original")):
        require(digest(folder/report[key])==report[meta]["sha256"],"视频换版，复核失效")
    keys={f"s{i}" for i in range(len(report["original"]["shots"]))}|{f"i{i}" for i in range(len(report["issues"]))}
    keys.update(f"r{i}" for i in range(len(report["film_shots"])))
    for trace in report.get("contacts",[]):
        require(all((folder/"frames"/f"t{n}.jpg").is_file() for n in trace["frames"]),"关键帧缺失，请重建报告")
    for n,h in report.get("evidence_hashes",{}).items():
        p=folder/"frames"/f"t{int(n)}.jpg"
        require(p.is_file() and digest(p)==h,"接触或结果证据图已改变")
    votes=answers["votes"]
    require(isinstance(votes,dict) and set(votes)<=keys and all(isinstance(v,dict) and v.get("vote") in ("accept","reject")
            and isinstance(v.get("comment",""),str) for v in votes.values()),"无效复核项")
    unreasoned=[f"i{i}" for i,e in enumerate(report["issues"]) if e.get("source") in
                ("动作依据核对","手部模型","选区测量","摄影测量") and not votes.get(f"i{i}",{}).get("comment","").strip()]
    return dict(requires_reason=unreasoned,pending=sorted(keys-set(votes)),rejected=[k for k,v in votes.items() if v["vote"]=="reject"],
                approved=not unreasoned and all(votes.get(k,{}).get("vote")=="accept" for k in keys))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["scan","draft","extract","plan","compile","camera","report","review","repair"])
    parser.add_argument("input",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--episode",type=Path)
    parser.add_argument("--folder",type=Path)
    a=parser.parse_args()
    out=a.out
    require(not out.exists(),"目标已存在，请换新版本目录或文件")
    if a.action=="draft":
        raw=load_plan(a.input)
        beats=[]
        cursor=0
        previous=None
        for c in raw["clips"]:
            base=cursor
            for i,b in enumerate(c["beats"],1):
                end=base+b["end"]
                beats.append(dict(start=cursor,end=end,bind=[c["id"],i],shot=b["shot"],line=b.get("line",""),
                            attention=action41.suggestions(b["shot"],b.get("line","")),consequences=[],
                            reverse=i==1 and c.get("join")=="reverse",
                            new_scene=i==1 and previous is not None and previous!=c.get("scene"),
                            verified=False,source="pending",
                            basis="",evidence=[],acting=dict.fromkeys(ACTING),events=[],enter={},exit={},causes={}))
                cursor=end
            previous=c.get("scene")
        from camera43 import propose
        for j,(b,original) in enumerate(zip(beats,[r for c in raw["clips"] for r in c["beats"]])):
            b["cut"]=bool(original.get("cut"))
            b["original_camera"]=original.get("camera","")
            clip=next(c for c in raw["clips"] if c["id"]==b["bind"][0])
            b["continue_action"]=b["bind"][1]==1 and clip.get("join")=="action"
            b["subject"]=original.get("speaker","") if not original.get("offscreen") else ""
            b["lens"]=propose(b,beats[j-1] if j else None)
        save(out,dict(version="4.3",episode_sha256=digest(a.input),initial={},beats=beats,reflow=False,
                      camera_examples=True,**({"ratio":raw["ratio"]} if "ratio" in raw else {})))
    elif a.action=="scan":
        save(out,scan(a.input))
    else:
        cfg=load_plan(a.input)
        if a.action=="compile":
            compile_episode(cfg,a.episode,out)
        elif a.action=="camera":
            from inspect43 import bind_checks
            save(out,bind_checks(cfg))
        elif a.action=="review":
            save(out,review(a.folder,cfg))
        elif a.action=="plan":
            save(out,plan(cfg))
        else:
            out.mkdir(parents=True)
            if a.action=="extract":
                save(out/"source.json",prepare(cfg,out))
            elif a.action=="repair":
                from repair40 import repair
                save(out/"recheck.json",repair(cfg,out))
            else:
                print("待审条目",report(cfg,out))
    print(out.resolve())


if __name__=="__main__":
    main()
