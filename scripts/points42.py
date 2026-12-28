"""复核者明确选择同一镜头内的物件或接触部位。仅在双向光流一致时跟踪。"""
from pathlib import Path
from copy import deepcopy
import cv2
import numpy as np
from fieldspec import require,load_plan
from measure40 import digest,frames,region
from kinematics42 import summarize
from library42 import store


def follow(path,spec,out):
    data=load_plan(spec["analysis"])
    require(digest(path)==data["sha256"],"选区片源不匹配")
    name=spec["id"]
    require(name not in data["tracks"] and name.isidentifier() and spec.get("basis"),"选区需新编号和复核依据")
    seeds=spec["seeds"]
    require(seeds and all(type(s["frame"])==int and data["start"]<=s["frame"]<data["end"] for s in seeds)
            and all(b["frame"]>a["frame"] for a,b in zip(seeds,seeds[1:])),"选区起点须按实帧先后排列")
    seed={s["frame"]:s for s in seeds};points=None;last=None
    end=spec.get("end",data["end"])
    require(seeds[-1]["frame"]<end<=data["end"],"选区末帧越界")
    width=480
    height=round(width*data["height"]/data["width"])
    scale=np.array([width,height])
    lost=[]
    for i,bgr in frames(path,range(seeds[0]["frame"],end)):
        row=data["samples"][i-data["start"]]
        gray=cv2.cvtColor(cv2.resize(bgr,(width,height),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
        if i in seed:
            mask=np.zeros_like(gray);box=seed[i]["box"]
            region(mask,box)[:]=255
            points=cv2.goodFeaturesToTrack(gray,60,.01,4,mask=mask)
            center=(np.array(box[:2])+np.array(box[2:]))/2
        elif points is not None:
            new,ok,_=cv2.calcOpticalFlowPyrLK(last,gray,points,None)
            rev,ok2,_=cv2.calcOpticalFlowPyrLK(gray,last,new,None)
            keep=(ok.ravel()>0)&(ok2.ravel()>0)&(np.linalg.norm(points-rev,axis=2).ravel()<1.25)
            offsets=(new-points)[:,0]
            if keep.sum()>=3:
                keep&=np.linalg.norm(offsets-np.median(offsets[keep],axis=0),axis=1)<8
            if keep.sum()<3 or row["change"]>45:
                points=None
            else:
                center+=np.median(offsets[keep],axis=0)/scale
                points=new[keep]
        last=gray
        if points is None or len(points)<3 or not np.all((center>=0)&(center<1)):
            lost.append(i);points=None
            if i not in seed:continue
        xy=center.round(5).tolist()
        row["tracks"].append(dict(id=name,kind="region",center=xy,points={"0":xy},angles={},
                                  provenance="manual" if i in seed else "flow",support=0 if points is None else len(points)))
    data.setdefault("regions",{})[name]=dict(seeds=seeds,lost=lost,basis=spec["basis"])
    require(not Path(out).exists(),"另存新测量文件")
    store(out,summarize(data))
    return dict(id=name,count=data["tracks"][name]["count"],lost=len(lost),approved=False)
