"""V4.2 单镜动作、摄像机、表演与试拍。所有命令默认离线。"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import numpy as np
import cv2

from fieldspec import load_plan,require
from measure40 import digest,frames,issue,metadata
from library42 import catalogue,store
from compare42 import paired,track,interval,background
from guide42 import export,draw,COLORS
from kinematics42 import extract
from bind42 import bind
from takes42 import dispatch,status

ROOT=Path(__file__).resolve().parents[1]


def shot(data,video):
    require(data["sha256"]==digest(video),"轨迹不属于该视频，请重测")
    return data


def hint(data,options):
    rows=interval(data,[options["first"],options["end"]])
    camera=background(rows)
    result=[]
    for key in options['tracks']:
        kind=data["tracks"][key]["kind"]
        point_id={"body":"0","hand":"0","face":"1","region":"0"}[kind]
        positions=[]
        for j in sorted(set([0,len(rows)//2,len(rows)-1])):
            it=track(rows[j],key)
            if it is None or it.get("ambiguous") or point_id not in it["points"]:continue
            x,y=it["points"][point_id]
            positions.append(f"{options['active'][0]/24+j/data['fps']:.2f}s ({x:.2f}, {y:.2f})")
        if positions:
            part={"body":"nose","face":"nose","hand":"wrist","region":"center"}[kind]
            result.append(f"{key} {part} position in screen fractions from top left: "+", ".join(positions)+".")
        if kind=="face":
            for k,label in (("jawOpen","jaw opening"),("browInnerUp","inner brow lift")):
                values=[(i,t["expression"][k]) for i,r in enumerate(rows)
                        if (t:=track(r,key)) and not t.get("ambiguous") and k in t.get("expression",{})]
                if len(values)<.65*len(rows):continue
                peak,value=max(values,key=lambda pair:pair[1])
                if value-min(v for _,v in values)>.15:
                    result.append(f"{key} strongest {label} near {options['active'][0]/24+peak/data['fps']:.2f}s.")
    if camera["coverage"]>.65 and abs(camera["roll"])>5:
        result.append(f"Background rolls about {abs(camera['roll']):.0f} degrees "+("clockwise." if camera["roll"]>0 else "counterclockwise."))
    return " ".join(result)


def guide(cfg,out):
    data=shot(load_plan(cfg["analysis"]),cfg["source"])
    out.mkdir(parents=True,exist_ok=False)
    manifest=export(data,cfg,out/"motion.mp4",cfg["source"])
    manifest["timing_hint"]=hint(data,manifest)
    manifest["analysis_sha256"]=digest(cfg["analysis"])
    store(out/"guide.json",manifest)
    return manifest


def match(spec,source,target):
    a=shot(load_plan(spec["source_analysis"]),source)
    b=shot(load_plan(spec["target_analysis"]),target)
    r=paired(a,b,spec)
    r["source_fps"]=a["fps"];r["target_fps"]=b["fps"]
    return a,b,r


def additions(cfg,src,film):
    items=[];flags=[]
    for spec in cfg.get("motion_pairs",[]):
        _,_,r=match(spec,src,film)
        items.append(r)
        t=r["target_fps"];first,last=r["anchors"][0][1],r["anchors"][-1][1]
        evidence=[v["target"]/t for v in r["worst"]] or [first/t,(first+last-1)/2/t,(last-1)/t]
        if r["review"]:
            flags.append(issue("动作对照",first/t,last/t,r["label"]+" · "+"，".join(r["review"]),
                         "按证据帧复看对应人物和地标，保留接触点，再决定调整切点或单镜补拍",
                         source="动作依据核对",confidence="中" if r["assessable"] else "低",evidence=evidence))
    return items,flags


def preview(path,analysis,key,sequence,overlay):
    # 单镜顺序解码，重复采样点复用上一帧，不将整集解入内存。
    it=iter(frames(path,sequence));previous=-1
    for f in sequence:
        if previous!=f:
            k,image=next(it);require(k==f,"对照解码帧不一致")
            h,w=image.shape[:2];factor=min(360/w,640/h)
            tw,th=round(w*factor),round(h*factor)
            small=cv2.resize(image,(tw,th),interpolation=cv2.INTER_AREA)
            sample=analysis["samples"][f-analysis["start"]]
            item=track(sample,key)
            if overlay and item and not item.get("ambiguous"):
                big=cv2.resize(small,(tw*2,th*2))
                draw(big,item,COLORS[0]);small=cv2.resize(big,(tw,th),interpolation=cv2.INTER_AREA)
            dst=np.zeros((640,360,3),np.uint8)
            x=(360-tw)//2;y=(640-th)//2;dst[y:y+th,x:x+tw]=small
            cv2.putText(dst,f"F{f}  {f/analysis['fps']:.2f}s",(8,24),0,.52,(240,235,155),1,cv2.LINE_AA)
            previous=f
        yield dst


def compare(cfg,out):
    out.mkdir(parents=True,exist_ok=False)
    cards=[]
    require(cfg.get("pairs"),"请指定对照镜头")
    for n,s in enumerate(cfg["pairs"],1):
        src=s["source"];target=s["target"]
        a,b,r=match(s,src,target)
        name=f"pair-{n:02}"
        rows=r["timeline"]
        count=max(1,round(len(rows)*24/a["fps"]))
        samples=[rows[min(len(rows)-1,round(i*a["fps"]/24))] for i in range(count)]
        cmd=["ffmpeg","-v","error","-nostdin","-n","-f","rawvideo","-s","720x640","-pix_fmt","bgr24","-r","24","-i","-",
             "-an","-c:v","libx264","-threads","3","-preset","veryfast","-crf","17","-pix_fmt","yuv420p","-movflags","+faststart",str(out/(name+".mp4"))]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            for left,right in zip(preview(src,a,r["source_track"],[x["source"] for x in samples],s.get("overlay",True)),
                                  preview(target,b,r["target_track"],[x["target"] for x in samples],s.get("overlay",True))):
                proc.stdin.write(np.hstack((left,right)).tobytes())
        require(proc.returncode==0,"动作对照编码失败")
        r["preview"]=name+".mp4";r["preview_frames"]=count
        r["preview_map"]=[v["source"] for v in samples]
        r["comment"]=s.get("comment","")
        store(out/(name+".json"),r)
        cards.append(r)
    template=(ROOT/"assets/motion42.html").read_text("utf8")
    (out/"index.html").write_text(template.replace("__PAIRS__",json.dumps(cards,ensure_ascii=False,allow_nan=False).replace("<","\\u003c")),"utf8")
    return [dict(label=c["label"],flags=c["review"],assessable=c["assessable"]) for c in cards]


def main(argv=None):
    arg=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    arg.add_argument("action",choices=["analyse","follow","guide","bind","compare","batch","status"])
    arg.add_argument("input",type=Path)
    arg.add_argument("--out",type=Path)
    arg.add_argument("--submit",action="store_true")
    arg.add_argument("--greenlight",action="store_true")
    arg.add_argument("--allow-source-pixels",action="store_true")
    arg.add_argument("--muse",type=Path)
    args=arg.parse_args(argv)
    if args.action=="status":
        return {f.stem:status(f) for f in args.input.glob("*.ticket")}
    data=load_plan(args.input)
    out=args.out;require(out is not None,"需要指定 --out")
    if args.action=="analyse":return dict(shots=len(catalogue(data,out)))
    if args.action=="follow":
        from points42 import follow
        return follow(data["source"],data,out)
    if args.action=="guide":return guide(data,out)
    if args.action=="bind":return bind(data["episode"],data["bindings"],out)
    if args.action=="compare":return compare(data,out)
    return dispatch(Path(data["episode"]),data["ids"],out,args.submit,args.greenlight,
                    data.get("parallel",2),args.muse,data.get("approvals"),args.allow_source_pixels)


if __name__=="__main__":
    try:
        print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (OSError,ValueError,TypeError,KeyError,ImportError,subprocess.SubprocessError) as ex:
        print(str(ex),file=sys.stderr);sys.exit(1)
