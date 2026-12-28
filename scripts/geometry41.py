"""可选的前景直边与手部可见性检查。仅输出复核候选。"""
from pathlib import Path
import cv2
import numpy as np
from fieldspec import require
from measure40 import frames, issue


def bar(image, pos, spec):
    # 竖直杆的上部作定位锚点，另一段不得被后景遮盖。坐标为原生像素。
    a,b=spec["anchor"]
    c,d=spec["inspect"]
    h,w=image.shape[:2]
    half=spec["half_width"]
    step=spec.get("search",half)
    margin=max(4,half//2)
    require(0<=a<b<=h and b-a>=20 and 0<=c<d<=h and half>=5 and step>=1,"前景区域或杆宽不合法")
    gray=cv2.cvtColor(image[a:b],cv2.COLOR_BGR2GRAY)
    p=np.median(gray,axis=0)
    best=None
    for i in range(max(half+margin,pos-step),min(w-half-margin,pos+step+1)):
        center=p[i-half+3:i+half-3].mean()
        outside=[p[i-half-margin:i-half].mean(),p[i+half:i+half+margin].mean()]
        sign=-1 if spec.get("light") else 1
        score=min((v-center)*sign for v in outside)
        if not best or score>best[0]:
            best=(score,i)
    if not best or best[0]<spec.get("contrast",42):
        return dict(state="lost")
    score,i=best
    edges=cv2.Canny(gray[:,i-half-margin:i+half+margin],18,48)
    lines=cv2.HoughLinesP(edges,1,np.pi/180,12,minLineLength=max(12,(b-a)//3),maxLineGap=4)
    if lines is None or not any(abs(u-v)<=4 for u,_,v,_ in lines.reshape(-1,4)):
        return dict(state="lost")
    radius=max(1,half//3)
    band=np.median(image[c:d,i-radius:i+radius],axis=1)
    # BGR 容许区间来自该镜头参照，默认从锚点颜色估计。
    ref=np.median(image[a:b,i-radius:i+radius],axis=(0,1))
    diff=np.max(np.abs(band-ref),axis=1)>spec.get("tolerance",46)
    if "max_red_blue" in spec:
        diff|=band[:,2]-band[:,0]>spec["max_red_blue"]
    if "max_green" in spec:
        diff|=band[:,1]>spec["max_green"]
    runs=np.flatnonzero(np.diff(np.r_[0,diff,0])).reshape(-1,2)
    longest=max([int(y-x) for x,y in runs] or [0])
    return dict(x=i,gap=longest,state="gap" if longest>=spec.get("min_gap",3*half) else "ok")


def hand_counts(path,spec,meta):
    import mediapipe as mp
    vision=mp.tasks.vision
    opts=vision.HandLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=Path(spec["model"]).read_bytes()),
                                     num_hands=spec.get("max_hands",4),running_mode=vision.RunningMode.VIDEO,
                                     min_hand_detection_confidence=.4,min_hand_presence_confidence=.45,min_tracking_confidence=.45)
    with vision.HandLandmarker.create_from_options(opts) as model:
        for i,x in frames(path,range(spec["first"],spec["end"])):
            if spec.get("box"):
                from measure40 import region
                x=region(x,spec["box"])
            inp=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(x,cv2.COLOR_BGR2RGB))
            r=model.detect_for_video(inp,round(i*1000/meta["fps"]))
            count=len(r.hand_landmarks)
            yield dict(frame=i,count=count,state="ok" if count==spec["expected"] else "hands")


def checks(path,meta,cfg):
    fps=meta["fps"]
    results=[];alerts=[]
    for kind in ["rails","hands"]:
        for spec in cfg.get(kind,[]):
            a,b=spec["first"],spec["end"]
            require(type(a)==int and type(b)==int and 0<=a<b<=meta["frames"],"检测区间超出解码帧")
            name=spec["id"]
            if kind=="rails":
                points=[]
                pos=spec["x"]
                for i,img in frames(path,range(a,b)):
                    r=bar(img,pos,spec)
                    points.append(dict(frame=i,**r))
                    pos=r.get("x",pos)
            else:
                try:
                    points=list(hand_counts(path,spec,meta))
                except (ImportError,OSError,RuntimeError,ValueError) as exc:
                    points=[dict(frame=i,state="unavailable") for i in range(a,b)]
                    results.append(dict(id=name,reason=str(exc)[:150]))
            results.append(dict(id=name,kind=kind,points=points))
            for label,code,note in [("lost","前景锚点丢失","检查运镜和锚点，不能判为通过"),
                                    ("gap","前景断裂候选","检查脸部和障碍的前后顺序"),
                                    ("hands","手部遮挡候选","可见手数与预期不同，复核手指归属和接触点"),
                                    ("unavailable","手部模型未运行","检查可选模型路径，改用目视复核")]:
                bad=[p["frame"] for p in points if p["state"]==label]
                if not bad:continue
                if label in ("gap","hands") and len(bad)<min(b-a,spec.get("min_frames",2)):
                    continue
                alerts.append(issue(code,bad[0]/fps,(bad[-1]+1)/fps,
                    f"{name} 共 {len(bad)}/{b-a} 帧，区间为首次至末次触发",note,confidence="中" if label=="gap" else "低",
                    source="选区测量" if kind=="rails" else "手部模型",evidence=[i/fps for i in sorted(set((bad[0],bad[len(bad)//2],bad[-1])))]))
    return results,alerts
