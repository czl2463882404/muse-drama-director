"""帧区间替换或局部遮罩合成，生成独立预览，向两端扩展实测。"""
from pathlib import Path
import subprocess

import cv2
import numpy as np

from fieldspec import require
from measure40 import frames,metadata,scan,digest,command
from sound40 import pcm


def repair(cfg,out):
    film=Path(cfg["film"])
    before=scan(film)
    a,b=cfg["in"],cfg["out"]
    fps,n=before["fps"],before["frames"]
    require(0<=a<b<=n,"修复帧区间无效")
    for x,y in cfg.get("protected",[]):
        require(not (x<a<y or x<b<y),"切点穿过保护动作")
    cuts=sorted(set(before["cuts"]+cfg.get("cuts",[])+[0,n]))
    left=max([v for v in cuts if v<a] or [0])
    right=min([v for v in cuts if v>b] or [n])
    W,H=before["width"],before["height"]
    dest=out/"after.mp4"
    replacement=Path(cfg["replacement"])
    meta=metadata(replacement)
    skip=cfg.get("skip",0)
    require(abs(meta["fps"]-fps)<.001 and skip>=0 and skip+b-a<=meta["frames"],"替换素材帧数或帧率不匹配")
    crop=cfg.get("side")
    require(crop in (None,"left","right"),"无效分屏")
    chain={"left":"crop=iw/2:ih:0:0,","right":"crop=iw/2:ih:iw/2:0,",None:""}[crop]
    args=["ffmpeg","-v","error","-i",str(film),"-i",str(replacement)]
    filters=f"[1:v]trim=start_frame={skip}:end_frame={skip+b-a},setpts=PTS-STARTPTS+{a}/{fps}/TB,{chain}scale={W}:{H},setsar=1[patch];"
    enabled=f"between(n,{a},{b-1})"
    if cfg.get("mask"):
        mask=metadata(cfg["mask"])
        require(mask["frames"]==n and mask["fps"]==fps,"蒙版应与整片逐帧对齐")
        args+=["-i",str(cfg["mask"])]
        filters+=f"[2:v]scale={W}:{H},format=gray,format=gbrp[mask];[0:v]split[original][base];[original]format=gbrp[orig];[base][patch]overlay=eof_action=pass:enable='{enabled}',format=gbrp[changed];[orig][changed][mask]maskedmerge,format=yuv420p[v]"
    else:
        filters+=f"[0:v][patch]overlay=eof_action=pass:enable='{enabled}'[v]"
    subprocess.run(args+["-filter_complex",filters,"-map","[v]","-map","0:a?","-c:a","copy","-c:v","libx264",
                         "-crf","15","-preset","veryfast","-pix_fmt","yuv420p",str(dest)],check=True)
    after=scan(dest)
    require(after["frames"]==n and abs(fps-after["fps"])<.001,"修复改变总帧数或帧率")
    same=not before["audio"] or (np.array_equal(pcm(film),pcm(dest)) and before["audio_offset"]==after["audio_offset"])
    require(same,"原声或偏移已变")
    windows=[]
    for name,u,v in [("上游",left,a),("修改",a,b),("下游",b,right)]:
        if v<=u:
            continue
        def stats(row):
            d=np.array(row["mad"][u:v])
            return dict(seam=round(float(d[0]),3),duplicates=int(np.sum(d[1:]<row["threshold"])),
                        issues=[x for x in row["issues"] if x["start"]<v/fps and x["end"]>u/fps])
        windows.append(dict(name=name,start=u,end=v,before=stats(before),after=stats(after)))
    for p,prefix in ((film,"before"),(dest,"after")):
        for i,x in frames(p,[i for i in [a-1,a,(a+b)//2,b-1,b] if 0<=i<n]):
            (out/f"{prefix}-{i}.jpg").write_bytes(cv2.imencode(".jpg",x)[1].tobytes())
    start=max(left,a-round(3*fps))
    stop=min(right,b+round(3*fps))
    filt=";".join(f"[{i}:v]trim=start_frame={start}:end_frame={stop},setpts=PTS-STARTPTS,scale=360:-2[x{i}]" for i in [0,1])
    filt+=";[x0][x1]hstack[v]"
    audio=[]
    if before["audio"]:
        filt+=f";[0:a]atrim=start={start/fps}:end={stop/fps},asetpts=PTS-STARTPTS[a]"
        audio=["-map","[a]","-c:a","aac"]
    command("ffmpeg","-v","error","-i",film,"-i",dest,"-filter_complex",filt,"-map","[v]",*audio,
            "-c:v","libx264","-pix_fmt","yuv420p",out/"compare.mp4")
    return dict(before=before["sha256"],after=after["sha256"],audio_same=same,frames=n,fps=fps,
                windows=windows,review="需复看遮挡、接触和上下游表演，旧版审批失效",approved=False)
