"""CPU 逐帧测量。只输出降维动作，不把原片像素写进动作参照。"""
from contextlib import ExitStack
from pathlib import Path
import math
import cv2
import numpy as np
from fieldspec import require
from measure40 import digest,frames,metadata

POSE=[0,2,5,7,8,11,12,13,14,15,16,23,24,25,26,27,28,29,30,31,32]
FACE=[1,33,263,13,14,152,10,61,291,159,145,386,374,468,473]
EXP="jawOpen eyeBlinkLeft eyeBlinkRight mouthSmileLeft mouthSmileRight browInnerUp browDownLeft browDownRight eyeLookInLeft eyeLookOutLeft eyeLookUpLeft eyeLookDownLeft".split()
BONES=[(11,12),(11,13),(13,15),(12,14),(14,16),(11,23),(12,24),(23,24),(23,25),(25,27),(24,26),(26,28),(27,31),(28,32)]
FINGERS=[(a,b) for f in [1,5,9,13,17] for a,b in [(0,f),(f,f+1),(f+1,f+2),(f+2,f+3)]]+[(5,9),(9,13),(13,17)]
PAIRS={"body":[(11,13,15),(12,14,16),(23,25,27),(24,26,28),(13,11,23),(14,12,24)],
       "hand":[(1,2,3),(5,6,7),(9,10,11),(13,14,15),(17,18,19)]}

def finite(x):
    return round(float(x),5)

def angles(kind,points,aspect):
    out={}
    for a,b,c in PAIRS.get(kind,[]):
        if not all(str(i) in points for i in [a,b,c]):continue
        u,v,w=[np.array(points[str(i)])*[aspect,1] for i in [a,b,c]]
        x=u-v;y=w-v
        norm=np.linalg.norm(x)*np.linalg.norm(y)
        if norm>1e-6:
            out[str(b)]=round(math.degrees(math.acos(float(np.clip(x@y/norm,-1,1)))),1)
    return out


def camera(old,new,mask=None,require_border=False):
    if old is None:return None
    p=cv2.goodFeaturesToTrack(old,150,.012,7,mask=mask)
    if p is None or len(p)<9:return None
    q,ok,_=cv2.calcOpticalFlowPyrLK(old,new,p,None,winSize=(19,19),maxLevel=2)
    if q is None:return None
    back,ret,_=cv2.calcOpticalFlowPyrLK(new,old,q,None,winSize=(19,19),maxLevel=2)
    if back is None:return None
    good=(ok.ravel()>0)&(ret.ravel()>0)&(np.linalg.norm(p-back,axis=2).ravel()<1.5)
    if sum(good)<9:return None
    A,inliers=cv2.estimateAffinePartial2D(p[good],q[good],method=cv2.RANSAC,ransacReprojThreshold=2)
    if A is None or inliers.sum()<8 or inliers.mean()<.5:return None
    h,w=new.shape
    spread=np.ptp(p[good][inliers.ravel()>0,0],axis=0)/[w,h]
    if min(spread)<.21:return None
    if require_border:
        points=p[good][inliers.ravel()>0,0]/[w,h]
        edge=points[(np.abs(points-.5)>.30).any(axis=1)]
        if len(edge)<5 or len(set(map(tuple,edge>.5)))<3:return None
    center=np.array([w,h])/2
    dx,dy=(A@np.r_[center,1]-center)/[w,h]
    scale=np.hypot(*A[:,0])
    if not .83<scale<1.2 or abs(dx)+abs(dy)>.26:return None
    return dict(dx=finite(dx),dy=finite(dy),zoom=finite(math.log(scale)),
                roll=finite(math.degrees(math.atan2(A[1,0],A[0,0]))),inliers=int(inliers.sum()),ratio=finite(inliers.mean()))


def models(stack,paths,limit):
    if not paths:return {}
    import mediapipe as mp
    V=mp.tasks.vision
    result={}
    for kind,path in paths.items():
        prefix={"body":"Pose","hand":"Hand","face":"Face"}[kind]
        opts=dict(base_options=mp.tasks.BaseOptions(model_asset_buffer=Path(path).read_bytes()),
                  running_mode=V.RunningMode.VIDEO)
        if kind=="body":opts.update(num_poses=limit,min_pose_detection_confidence=.42,min_pose_presence_confidence=.42)
        if kind=="hand":opts.update(num_hands=min(limit*2,6),min_hand_detection_confidence=.4,min_hand_presence_confidence=.45)
        if kind=="face":opts.update(num_faces=limit,output_face_blendshapes=True,min_face_detection_confidence=.4)
        config=getattr(V,prefix+"LandmarkerOptions")(**opts)
        result[kind]=stack.enter_context(getattr(V,prefix+"Landmarker").create_from_options(config))
    return result


def detect(frame,models,timestamp):
    if not models:return []
    import mediapipe as mp
    image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
    result=[]
    for kind,model in models.items():
        r=model.detect_for_video(image,timestamp)
        rows=getattr(r,dict(face="face_landmarks",body="pose_landmarks",hand="hand_landmarks")[kind])
        for n,lms in enumerate(rows):
            ids=dict(body=POSE,face=FACE,hand=range(21))[kind]
            points={str(i):[finite(lms[i].x),finite(lms[i].y)] for i in ids if i<len(lms)
                    and 0<=lms[i].x<1 and 0<=lms[i].y<1 and (kind!="body" or
                    min(lms[i].visibility,lms[i].presence)>=.48)}
            if len(points)<4:continue
            pts=np.array(list(points.values()))
            low=pts.min(0);hi=pts.max(0)
            item=dict(kind=kind,points=points,center=np.round((low+hi)/2,5).tolist(),
                      box=np.round(np.r_[low,hi],5).tolist(),size=finite(np.linalg.norm(hi-low)),
                      angles=angles(kind,points,frame.shape[1]/frame.shape[0]))
            if kind=="face":
                item["expression"]={s.category_name:finite(s.score) for s in r.face_blendshapes[n] if s.category_name in EXP}
                if all(str(i) in points for i in (1,33,263)):
                    left,right=points["33"][0],points["263"][0]
                    if abs(right-left)>.02:
                        item["expression"]["turn"]=finite((points["1"][0]-left)/(right-left)-.5)
            if kind=="hand":
                item.update(side_hint=r.handedness[n][0].category_name,side_score=finite(r.handedness[n][0].score))
            result.append(item)
    return result


def assign(items,history,index,counters):
    # 每镜单独编号。近距离交叉时明确提审，不将序号当身份。
    edges=[]
    for j,item in enumerate(items):
        distances=[]
        for key,(i,last) in history.items():
            if index-i>3 or item["kind"]!=last["kind"]:continue
            common=item["points"].keys()&last["points"].keys()
            if len(common)<3:continue
            motion=np.median([math.dist(item["points"][k],last["points"][k]) for k in common])
            cost=float(motion)+.15*abs(item["size"]-last["size"])
            if cost<.14+.035*(index-i):
                edges.append((cost,j,key));distances.append(cost)
        if len(distances)>1 and sorted(distances)[1]-min(distances)<.025:item["ambiguous"]=True
    used=set()
    for cost,j,key in sorted(edges):
        if "id" not in items[j] and key not in used:
            items[j]["id"]=key;used.add(key)
    for item in sorted(items,key=lambda i:-i["size"]):
        if "id" not in item:
            k=item["kind"];counters[k]=counters.get(k,0)+1
            item["id"]=k+str(counters[k])
        history[item["id"]]=(index,item)


def extract(path,start,end,paths,limit=2,info=None):
    m=info or metadata(path)
    require(0<=start<end<=m["frames"] and 1<=limit<=6,"镜头边界或人数无效")
    out=[];prev=mask=None;history={};counters={}
    with ExitStack() as stack:
        runners=models(stack,paths,limit)
        for i,frame in frames(path,range(start,end)):
            h,w=frame.shape[:2];scale=min(1,640/max(h,w))
            x=cv2.resize(frame,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
            gray=cv2.cvtColor(cv2.resize(x,None,fx=.55,fy=.55,interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            motion=camera(prev,gray,mask)
            diff=finite(cv2.absdiff(prev,gray).mean()) if prev is not None else 0
            items=detect(x,runners,round((i-start)*1000/m["fps"]))
            assign(items,history,i,counters)
            mask=np.full(gray.shape,255,np.uint8)
            for it in items:
                l,t,r,b=(np.array(it["box"])*([gray.shape[1],gray.shape[0]]*2)).astype(int)
                mask[max(0,t-6):b+6,max(0,l-6):r+6]=0
            prev=gray
            out.append(dict(frame=i,time=finite((i-start)/m["fps"]),camera=motion,change=diff,tracks=items))
    return summarize(dict(version="4.2",sha256=m["sha256"],width=m["width"],height=m["height"],fps=m["fps"],
                    start=start,end=end,duration=finite((end-start)/m["fps"]),samples=out,models={k:digest(p) for k,p in paths.items()}))


def summarize(data):
    rows=data["samples"];tracks={};last={};totals={k:0. for k in ("dx","dy","zoom","roll")}
    for n,r in enumerate(rows):
        if r["camera"]:
            for k in totals:totals[k]+=r["camera"][k]
        for it in r["tracks"]:
            k=it["id"];stats=tracks.setdefault(k,dict(kind=it["kind"],count=0,ambiguous=0,travel=0,first=r["frame"],max_speed=0))
            stats["count"]+=1;stats["last"]=r["frame"];stats["ambiguous"]+=int(it.get("ambiguous",False))
            if k in last and last[k][0]==n-1:
                earlier=last[k][1]
                common=earlier["points"].keys()&it["points"].keys()
                if common:
                    delta=finite(np.median([math.dist(earlier["points"][p],it["points"][p]) for p in common]))
                    stats["travel"]+=delta
                    if delta>stats["max_speed"]:stats.update(max_speed=delta,peak=r["frame"])
            last[k]=n,it
    for s in tracks.values():
        s["coverage"]=finite(s["count"]/len(rows));s["travel"]=finite(s["travel"]);s["max_speed"]=finite(s["max_speed"]*data["fps"])
    data["tracks"]=tracks
    data["background"]=dict(coverage=finite(sum(r["camera"] is not None for r in rows)/max(1,len(rows)-1)),**{k:finite(x) for k,x in totals.items()})
    return data
