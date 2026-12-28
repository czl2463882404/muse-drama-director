"""准备一条静音示范，按原时间采样，保持画幅。仅显式选 clip 才取原像素。"""
from pathlib import Path
import cv2
import numpy as np
import subprocess
import math
from measure40 import digest,metadata,frames
from fieldspec import require
from kinematics42 import BONES,FINGERS,finite
from story import SIZES

COLORS=[(215,210,80),(48,169,255),(195,114,242),(121,210,86),(197,171,88),(140,108,252)]


def draw(canvas,item,color):
    h,w=canvas.shape[:2]
    p={int(i):(round(a*w),round(b*h)) for i,(a,b) in item["points"].items()}
    def line(i,j,size,col=color):
        if i in p and j in p:cv2.line(canvas,p[i],p[j],col,size,cv2.LINE_AA)
    if item["kind"]=="region":
        cv2.circle(canvas,p[0],15,color,4,cv2.LINE_AA)
        cv2.drawMarker(canvas,p[0],color,cv2.MARKER_CROSS,18,2)
    elif item["kind"]=="body":
        for a,b in BONES:line(a,b,10)
        if 11 in p and 12 in p:
            mid=tuple((a+b)//2 for a,b in zip(p[11],p[12]))
            if 0 in p:
                cv2.line(canvas,mid,p[0],color,9,cv2.LINE_AA)
                width=max(10,int(math.dist(p[11],p[12])*.215))
                cv2.ellipse(canvas,p[0],(width,int(width*1.32)),0,0,360,color,5,cv2.LINE_AA)
        for j in p:
            if j==0 or j>10:cv2.circle(canvas,p[j],7,(235,240,245),-1,cv2.LINE_AA)
    elif item["kind"]=="face":
        for a,b in [(10,33),(10,263),(33,152),(263,152),(33,1),(263,1),(61,13),(291,13),(61,14),(291,14),(159,145),(386,374)]:
            line(a,b,4)
        for j in p:cv2.circle(canvas,p[j],5,color,-1,cv2.LINE_AA)
    else:
        for a,b in FINGERS:line(a,b,6)
        for j in p:cv2.circle(canvas,p[j],5,color,-1,cv2.LINE_AA)
    return canvas


def timeline(data,start,end,ids):
    require(data["start"]<=start<end<=data["end"],"参考范围超出轨迹")
    rows=data["samples"][start-data["start"]:end-data["start"]]
    require(len(rows)==end-start and all(e["frame"]==start+i for i,e in enumerate(rows)),"缺帧或镜头索引不符")
    return [[it for it in row["tracks"] if it["id"] in ids] for row in rows]


def export(data,cfg,path,source=None):
    first=cfg.get("first",data["start"]);end=cfg.get("end",data["end"])
    require(type(first)==type(end)==int,"片段边界须为整数帧")
    ids=cfg.get("tracks",[]);mode=cfg.get("mode","skeleton")
    fps=data["fps"];duration=(end-first)/fps
    require(mode in ("skeleton","clip") and 0<duration<=30,"示范只支持骨架或 30 秒内单段")
    seconds=cfg.get("seconds",max(4,math.ceil(duration-1e-5)))
    require(type(seconds)==int and 4<=seconds<=30,"视频目标必须为 4–30 秒整数")
    require(seconds>=duration-.5/24,"动作不能为凑时间截尾，请扩大生成时长")
    window=timeline(data,first,end,ids)
    if mode=="skeleton":
        require(1<=len(ids)<=len(COLORS) and len(ids)==len(set(ids)),"请选择 1 至 6 条独立轨迹")
        require(all(k in data["tracks"] for k in ids),"指定的轨迹不存在")
        coverage={k:sum(any(x["id"]==k and not x.get("ambiguous") for x in row) for row in window)/len(window) for k in ids}
        require(min(coverage.values())>=.65,"排除歧义后可见覆盖不足 65%，请复看、缩短范围或更换示范")
    else:
        require(source and cfg.get("allow_source_pixels") is True and digest(source)==data['sha256'],"取实拍片段需确认像素使用并匹配片源")
        coverage={}
    if mode=="clip":require(not ids,"原片像素模式不叠加轨迹")
    ratio=cfg.get('ratio','9:16')
    require(ratio in SIZES,"未知画幅")
    W,H=SIZES[ratio]
    sw,sh=data["width"],data["height"]
    scale=min(W/sw,H/sh);w,h=round(sw*scale),round(sh*scale)
    l,t=(W-w)//2,(H-h)//2
    require(not Path(path).exists(),"参考输出已存在")
    args=["ffmpeg","-v","error","-nostdin","-n","-f","rawvideo","-pix_fmt","bgr24","-s",f"{W}x{H}","-framerate","24","-i","-","-an","-c:v","libx264","-threads","3","-crf","15","-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",str(path)]
    count=seconds*24
    active=min(count,round(duration*24))
    require(active>=1,"没有可用示范帧")
    # 短拍均分片头片尾余量。未观测不插值，不伪造接触。
    lead=(count-active)//2
    indexes=[min(end-1,first+round(np.clip(i-lead,0,active-1)*fps/24)) for i in range(count)]
    stream=iter(frames(source,indexes)) if mode=="clip" else None
    prev=-1
    with subprocess.Popen(args,stdin=subprocess.PIPE) as proc:
        for i in indexes:
            if i!=prev:
                canvas=np.zeros((H,W,3),np.uint8)
                area=canvas[t:t+h,l:l+w]
                if stream:
                    k,src=next(stream);require(k==i,"参考解码偏移")
                    area[:]=cv2.resize(src,(w,h),interpolation=cv2.INTER_AREA)
                else:
                    for item in window[i-first]:draw(area,item,COLORS[ids.index(item["id"])])
                prev=i
            proc.stdin.write(canvas.tobytes())
    require(proc.returncode==0,"示范编码失败")
    info=metadata(path)
    require(info["frames"]==count and info["fps"]==24 and not info["audio"],"示范长度或音轨异常")
    return dict(source_sha256=data["sha256"],mode=mode,first=first,end=end,ratio=ratio,seconds=seconds,
                active=[lead,lead+active],source_frames=indexes,tracks=ids,coverage=coverage,
                ambiguous=sum(any(i.get("ambiguous") for i in row) for row in window),
                blanks=sum(not row for row in window) if not stream else 0,sha256=info["sha256"],reviewed=False)
