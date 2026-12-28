"""从已备独立音效按成片帧建立试听轨，不修改母带或混入原版拟音。"""
import argparse
import json
from pathlib import Path
import subprocess

import numpy as np
from fieldspec import load_plan, require
from measure40 import metadata
from sound40 import RATE, pcm, audit


def render(cfg,out):
    m=metadata(cfg["film"])
    fx=np.zeros(round(m["duration"]*RATE),np.float32)
    cues=[]
    library={}
    for raw in cfg["cues"]:
        if "frame" not in raw or "file" not in raw:
            continue
        cue=dict(raw)
        require(0<=cue["frame"]<m["frames"],"声音锚点越界")
        path=cue["file"]
        if path not in library:
            library[path]=pcm(path)
        a,b=[round(t*RATE) for t in cue["trim"]]
        clip=library[path][a:b].copy()
        require(0<=a<b<=len(library[path]) and np.max(abs(clip))>1e-6,"干声范围无效")
        attack=int(np.argmax(np.abs(clip)>.18*np.abs(clip).max()))
        start=round(cue["frame"]*RATE/m["fps"])-attack
        require(start>=0,"音效起音前留白超出片头，需调整 trim")
        clip*=10**(cue.get("db",-18)/20)/np.max(abs(clip))
        size=min(len(clip),len(fx)-start)
        fade=min(80,size//3)
        if fade:
            clip[:fade]*=np.linspace(0,1,fade)
            clip[size-fade:size]*=np.linspace(1,0,fade)
        fx[start:start+size]+=clip[:size]
        cues.append(dict(cue,start=start/RATE))
    require(cues,"请绑定成片帧与干声区间")
    require(np.max(abs(fx))<1,"叠加削波，降低增益")
    out.mkdir(parents=True,exist_ok=False)
    target=out/"preview.wav"
    subprocess.run(["ffmpeg","-v","error","-f","f32le","-ar",str(RATE),"-ac","1","-i","-",
                    "-c:a","pcm_s24le",str(target)],input=fx.tobytes(),check=True)
    snd,issues=audit(target,dict(m,audio=True,audio_duration=m["duration"],audio_offset=0),dict(cues=cues))
    result=dict(film_sha256=m["sha256"],timeline=snd["timeline"],level=snd["level"],
                issues=[i for i in issues if i["code"]!="混音复核"],
                use="单声道试听轨，核对帧点后在原工程逐条替换。禁止叠加到已含同音效的混音。")
    (out/"alignment.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print(len(render(load_plan(a.input),a.out)["timeline"]),"个试听事件")
