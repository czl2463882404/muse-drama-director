"""逐帧信号、局部光流和可选的人脸参考比对。帧区间为左闭右开。"""
import hashlib
import json
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for buf in iter(lambda: f.read(1 << 20), b""):
            h.update(buf)
    return h.hexdigest()


def command(*args):
    return subprocess.check_output(list(map(str, args)), stderr=subprocess.PIPE)


def metadata(path):
    info = json.loads(command("ffprobe", "-v", "error", "-show_streams", "-of", "json", path))
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
    pts = command("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                  "frame=best_effort_timestamp_time", "-of", "csv=p=0", path)
    pts = [float(t.split(b",")[0]) for t in pts.splitlines() if t.strip()]
    if len(pts) < 2 or min(np.diff(pts)) <= 0:
        raise ValueError("需要有连续递增时间戳的视频")
    fps = round(float((len(pts)-1)/(pts[-1]-pts[0])),6)
    if abs(fps - round(fps)) < .002:
        fps = round(fps)
    if np.max(np.abs(np.array(pts)-pts[0]-np.arange(len(pts))/fps)) > .5/fps:
        raise ValueError("可变帧率或时间码跳跃，请先统一 CFR，重新拆镜")
    return dict(sha256=digest(path), frames=len(pts), fps=fps, width=v["width"], height=v["height"],
                duration=len(pts)/fps, audio=bool(a), audio_duration=float(a.get("duration", 0)),
                audio_offset=round(float(a.get("start_time", 0))-pts[0], 5))


def issue(code, start, end, note, fix, severity="中", confidence="中", source="信号", **extra):
    return dict(code=code, start=float(start), end=float(end), note=note, fix=fix,
                severity=severity, confidence=confidence, source=source, **extra)


def frames(path, indices):
    ids = sorted(set(map(int, indices)))
    if not ids:
        return
    c = cv2.VideoCapture(str(path))
    try:
        n = 0
        for i in ids:
            if i < 0:
                raise ValueError("负帧号")
            if i-n > 90:
                c.set(cv2.CAP_PROP_POS_FRAMES, i)
                n = i
            while n < i:
                if not c.grab():
                    raise ValueError(f"解码失败 {path} 帧 {n}")
                n += 1
            ok, x = c.read()
            if not ok:
                raise ValueError(f"取帧失败 {path} 帧 {i}")
            yield i, x
            n += 1
    finally:
        c.release()


def motion(d, fps, threshold=.45):
    # d[i] 比较 i-1 与 i。将静止段与运动夹杂重复的节奏问题分开。
    out = []
    d = np.array(d, float)
    low = d < threshold
    low[0] = False
    edges = np.flatnonzero(np.diff(np.r_[0, low, 0])).reshape(-1, 2)
    # 重编码的 I 帧可能短暂高于阈值。仅合并两侧都有持续低差的弱间隙。
    spans=[]
    for i,j in edges:
        if (spans and i-spans[-1][1]<=2 and j-i>=4 and spans[-1][1]-spans[-1][0]>=4
                and np.max(d[spans[-1][1]:i])<max(2,threshold*3)):
            spans[-1][1]=j
        else:
            spans.append([i,j])
    for i, j in spans:
        if j-i >= fps*.45:
            out.append(issue("静止候选", (i-1)/fps, j/fps, f"区间内 {int(low[i:j].sum())}/{j-i} 次低差，核实是否有意定格",
                             "对读停顿与原素材，核对呼吸和眼睛", confidence="低"))
        if j-i >= fps*.25:
            low[i:j] = False
    pos = np.flatnonzero(low)
    for g in np.split(pos, np.where(np.diff(pos) > max(6, fps*.33))[0]+1):
        if len(g) < max(4, int(fps*.16)):
            continue
        i, j = int(g[0]-1), int(g[-1]+1)
        part = d[i+1:j]
        ratio = float(np.mean(part < threshold))
        if ratio >= .15 and np.sum(part >= 1.2) >= 3:
            out.append(issue("运动夹帧", i/fps, j/fps, f"相邻帧低差 {ratio:.1%}，MAD < {threshold}",
                             "回查变速和源帧，先恢复实速，再分镜插帧检查重影", "高" if ratio>.3 else "中","高"))
    for i in range(1, len(d)-1):
        if min(d[i:i+2])>35 and max(d[max(0,i-2):i],default=0)<12 and max(d[i+2:i+4],default=0)<12:
            out.append(issue("单帧突变",i/fps,(i+1)/fps,"相邻双峰，可能是闪白或物体闪现","对看前后两帧",confidence="低"))
    return out


def scan(path, threshold=.45, side=None):
    meta = metadata(path)
    fps = meta["fps"]
    prev = None
    diffs, hist = [], []
    for i, frame in frames(path, range(meta["frames"])):
        if side:
            frame = np.hsplit(frame,2)[side=="right"]
        gray = cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        x = cv2.resize(gray,(180,320),interpolation=cv2.INTER_AREA)
        h = cv2.calcHist([x],[0],None,[32],[0,256])
        diffs.append(0 if prev is None else round(float(cv2.absdiff(x,prev).mean()),4))
        hist.append(0 if prev is None else cv2.compareHist(h,old,cv2.HISTCMP_BHATTACHARYYA))
        prev, old = x,h
    cuts = [0]
    d = np.array(diffs)
    for i in range(1,len(d)):
        base = np.median(d[max(0,i-6):i+7])
        if d[i] > max(13,2.3*base) and (hist[i]>.18 or d[i]>35) and i-cuts[-1]>=fps*.2:
            cuts.append(i)
    return dict(**meta, side=side, threshold=threshold, cuts=cuts, mad=diffs, issues=motion(d,fps,threshold))


def region(frame, box):
    a,b,c,d = box
    if not (0<=a<c<=1 and 0<=b<d<=1):
        raise ValueError("ROI 必须为归一化左上、右下坐标")
    h,w = frame.shape[:2]
    return frame[int(b*h):int(d*h),int(a*w):int(c*w)]


def palette(path, samples, fps):
    """同一实物由复核者指定，不从色差猜物体身份。"""
    rows, issues = [], []
    for s in samples:
        i = round(s["time"]*fps)
        x = region(next(frames(path,[i]))[1],s["box"])
        hsv = cv2.cvtColor(x,cv2.COLOR_BGR2HSV)
        valid = hsv[(hsv[:,:,1]>65)&(hsv[:,:,2]>35)]
        hue = int(np.argmax(np.bincount(valid[:,0]//5))*10+5) if len(valid)>.08*x.shape[0]*x.shape[1] else None
        row = dict(**s, frame=i, hue=hue)
        before = next((r for r in reversed(rows) if r["id"]==s["id"] and r["hue"] is not None),None)
        if before and hue is not None:
            delta = abs(before["hue"]-hue)
            if min(delta,360-delta)>35:
                issues.append(issue("选区色相变化",s["time"],s["time"]+1/fps,
                    f'{s["id"]} 主色相 {before["hue"]}° → {hue}°，选区由复核者提供',
                    "核对灯色、反光、形状和换手",source="选区测量",evidence=[before["time"],s["time"]]))
        rows.append(row)
    return rows,issues


def track(path, spec, fps, cuts):
    """稀疏 LK 双向验证，不跨切点，不在遮挡后猜测落点。"""
    a,b = round(spec["start"]*fps),round(spec["end"]*fps)
    result = []
    for i,x in frames(path,range(a,b)):
        gray = cv2.cvtColor(cv2.resize(x,(360,640)),cv2.COLOR_BGR2GRAY)
        if i == a:
            mask = np.zeros_like(gray)
            region(mask,spec["box"])[:]=255
            p = cv2.goodFeaturesToTrack(gray,50,.01,5,mask=mask)
        elif i in cuts:
            return result,"切镜"
        elif p is not None:
            q,ok,_ = cv2.calcOpticalFlowPyrLK(last,gray,p,None)
            r,back,_ = cv2.calcOpticalFlowPyrLK(gray,last,q,None)
            keep = (ok.ravel()>0)&(back.ravel()>0)&(np.linalg.norm(p-r,axis=2).ravel()<1.5)
            p = q[keep]
        if p is None or len(p)<3:
            return result,"有效跟踪点不足"
        last = gray
        xy = np.median(p[:,0],axis=0)/[360,640]
        result.append([i,*xy.round(4).tolist(),len(p)])
    return result,"完成"


def faces(path, cfg, fps):
    det = cv2.FaceDetectorYN.create(str(cfg["yunet"]),"",(360,640),.78)
    rec = cv2.FaceRecognizerSF.create(str(cfg["sface"]),"") if cfg.get("sface") else None
    def read(x):
        factor = 640/max(x.shape[:2])
        x = cv2.resize(x,None,fx=factor,fy=factor)
        det.setInputSize((x.shape[1],x.shape[0]))
        found = det.detect(x)[1]
        for box in sorted([] if found is None else found,key=lambda r:-r[2]*r[3]):
            if min(box[2:4])<30:
                continue
            vec = rec.feature(rec.alignCrop(x,box)).copy() if rec else None
            yield ((box[:4]/np.array([x.shape[1],x.shape[0]]*2)).round(3).tolist()),vec
    ref = {}
    for name,v in cfg.get("references",{}).items():
        x = next(frames(path,[round(v*fps)]))[1] if isinstance(v,(int,float)) else cv2.imdecode(np.fromfile(v,np.uint8),1)
        if not rec or x is None:
            raise ValueError("人脸比对需 SFace 和可读的定妆图")
        best = next(read(x),None)
        if best is None:
            raise ValueError("参考帧未找到清晰正脸 "+name)
        ref[name] = best[1]
    rows, problems = [],[]
    for i,x in frames(path,[round(s["time"]*fps) for s in cfg["samples"]]):
        s = next(s for s in cfg["samples"] if round(s["time"]*fps)==i)
        boxes = [dict(box=box,scores={k:round(rec.match(v,r,0),3) for k,r in ref.items()}) for box,v in read(x)]
        rows.append(dict(frame=i,faces=boxes))
        why = ""
        if len(boxes)>s.get("max_faces",999):
            why = "可见人脸数超过预期"
        if s.get("lead") and boxes and ref:
            scores = boxes[0]["scores"]
            name = max(scores,key=scores.get)
            if scores[s["lead"]]<cfg.get("minimum",.36) or scores[name]-scores[s["lead"]]>.08:
                why += f' 主脸与 {s["lead"]} 参考不符，检查换位、侧脸或漂移 {scores}'
        if why or (s.get("lead") and not boxes):
            problems.append(issue("人脸复核",i/fps,(i+1)/fps,why or "主脸不可测","与同角度定妆图及前一镜复核",confidence="低",source="人脸模型"))
    return rows,problems
