"""同一表演的跨片测量。不依赖像素相似度或人脸身份相似度。"""
from pathlib import Path
import math
import numpy as np
from fieldspec import require
from kinematics42 import finite

def interval(data,span=None):
    a,b=span or (data["start"],data["end"])
    require(type(a)==int and type(b)==int and data["start"]<=a<b<=data["end"],"区间应在单镜内，帧号含头不含尾")
    seq=data["samples"][a-data["start"]:b-data["start"]]
    require(len(seq)==b-a and all(r["frame"]==a+i for i,r in enumerate(seq)),"测量样本不完整")
    return seq


def track(row,key):
    return next((r for r in row["tracks"] if r["id"]==key),None)


def background(seq):
    steps=[r["camera"] for r in seq[1:] if r["camera"]]
    return dict(coverage=finite(len(steps)/max(1,len(seq)-1)),**{name:finite(sum(r[name] for r in steps)) for name in ["dx","dy","zoom","roll"]})


def distance(p,q):
    return math.hypot(p[0]-q[0],p[1]-q[1])


def metric(values):
    valid=[x for x in values if x is not None]
    return dict(count=len(valid),coverage=finite(len(valid)/len(values)),mae=finite(np.mean(valid)) if valid else None,
                p90=finite(np.percentile(valid,90)) if valid else None)


def point(item,name):
    if item is None:return None
    if name=="shoulders":
        p=item["points"]
        return [(a+b)/2 for a,b in zip(p["11"],p["12"])] if "11" in p and "12" in p else None
    return item["points"].get(str(name))


def span_pixels(item,aspect):
    if item["kind"]=="region":return None
    a,b={"body":("11","12"),"hand":("5","17"),"face":("33","263")}[item["kind"]]
    p,q=point(item,a),point(item,b)
    if not p or not q:return None
    return math.hypot((p[0]-q[0])*aspect,p[1]-q[1])


def paired(source,target,spec):
    A=interval(source,spec.get("source_range"));B=interval(target,spec.get("target_range"))
    ka=spec["source_track"];kb=spec["target_track"]
    require(ka in source["tracks"] and kb in target["tracks"],"轨迹编号不存在")
    kind=source["tracks"][ka]["kind"]
    require(kind==target["tracks"][kb]["kind"],"不能混比手、脸和全身")
    sa=source["width"]/source["height"];sb=target["width"]/target["height"]
    require(abs(sa-sb)<.02,"先统一画幅，不能把裁切差异算作动作漂移")
    primary=spec.get("point",dict(body=0,hand=0,face=1,region=0)[kind])
    anchors=spec.get("anchors",[])
    pairs=[[A[0]["frame"],B[0]["frame"]],*anchors,[A[-1]["frame"]+1,B[-1]["frame"]+1]]
    require(all(len(p)==2 and all(type(n)==int for n in p) for p in pairs) and np.all(np.diff(pairs,axis=0)>0),
            "实帧锚点须在区间内且双向严格递增")
    x,y=np.array(pairs).T
    timeline=[];positions=[];scales=[];angle_err=[];velocities=[];expressions={};joints={};flags=[]
    for i,r in enumerate(A):
        j=min(len(B)-1,round(float(np.interp(r["frame"],x,y)))-B[0]["frame"])
        l=track(r,ka);h=track(B[j],kb)
        state="ok"
        if not l or not h:state="missing"
        elif l.get("ambiguous") or h.get("ambiguous"):state="ambiguous"
        pos1=point(l,primary);pos2=point(h,primary)
        if state=="ok" and (pos1 is None or pos2 is None):state="missing"
        p=scale=ang=vel=None
        if state=="ok":
            p=finite(distance(pos1,pos2))
            s1,s2=span_pixels(l,sa),span_pixels(h,sb)
            if s1 and s2:scale=finite(abs(s1-s2))
            shared=sorted(l["angles"].keys()&h["angles"].keys())
            errors=[abs(l["angles"][a]-h["angles"][a]) for a in shared]
            if errors:ang=finite(np.mean(errors))
            for k in shared:joints.setdefault(k,[]).append(abs(l["angles"][k]-h["angles"][k]))
            for k in l.get("expression",{}).keys()&h.get("expression",{}).keys():
                expressions.setdefault(k,[]).append([i,l["expression"][k],h["expression"][k],j])
            if timeline and timeline[-1]["state"]=="ok" and j+B[0]["frame"]>timeline[-1]["target"]:
                last=timeline[-1]
                va=(np.array(pos1)-last["a"])*source["fps"]
                vb=(np.array(pos2)-last["b"])*target["fps"]/(B[j]["frame"]-last["target"])
                vel=finite(np.linalg.norm(va-vb))
        timeline.append(dict(source=r["frame"],target=B[j]["frame"],state=state,a=pos1,b=pos2,
                             position=p,scale=scale,mean_angle=ang,speed_error=vel))
        positions.append(p);scales.append(scale);angle_err.append(ang);velocities.append(vel)
    stats=dict(position=metric(positions),scale=metric(scales),angles=metric(angle_err),speed=metric(velocities))
    metrics={}
    for k,rows in expressions.items():
        rows=np.array(rows)
        a,b=rows[:,1],rows[:,2]
        active=min(np.ptp(a),np.ptp(b))>=.04
        metrics[k]=dict(mae=finite(np.abs(a-b).mean()),count=len(rows),
                peak_shift_ms=round((rows[b.argmax(),3]/target["fps"]-rows[a.argmax(),0]/source["fps"])*1000) if active else None)
    if stats["position"]["coverage"]<.65:
        for m in stats.values():m.update(mae=None,p90=None)
        metrics={};joints={}
    offset=finite(len(B)/target["fps"]-len(A)/source["fps"])
    ca,cb=background(A),background(B)
    if stats["position"]["coverage"]<.65:flags.append("有效重叠不足，拒绝判定还原")
    if any(z["state"]=="ambiguous" for z in timeline):flags.append("候选身份交叉，已排除歧义帧")
    if abs(offset)>.12:flags.append("总时长不同，复查节拍")
    if min(ca["coverage"],cb["coverage"])<.6:flags.append("背景特征覆盖不足")
    if any(z["change"]>45 for s in (A,B) for z in s[1:]):flags.append("疑似切点或闪光，分镜核查")
    if stats["position"]["mae"] is not None and stats["position"]["mae"]>.08:flags.append("主体位置偏差，核对起始构图和跟随")
    if abs(ca["roll"]-cb["roll"])>10:flags.append("背景滚转差异，核对镜头方向")
    if kind=="region":flags.append("选区只估计平移，复核目标是否跟丢")
    if kind in ("body","hand") and stats["angles"]["coverage"]<.5:flags.append("可见关节不足，需更宽景别或局部插镜")
    if kind=="hand":flags.append("左右手按演员自身复核，二维重叠不证明受力")
    if any(abs(ca[k]-cb[k])>.20 for k in ("dx","dy","zoom")):
        flags.append("背景平移或缩放差异，复查机位和前景遮挡")
    if stats["angles"]["mae"] is not None and stats["angles"]["mae"]>20:
        flags.append("可见关节角度差异较大，复看肢体归属")
    if kind=="face" and any(v["peak_shift_ms"] is not None and abs(v["peak_shift_ms"])>300 for v in metrics.values()):
        flags.append("表情峰值差异，核对眼神、口型和对白停顿")
    timing=[]
    for event in spec.get("events",[]):
        a,b=event["source"],event.get("target")
        require(type(a)==int and A[0]["frame"]<=a<=A[-1]["frame"],"原事件越界")
        require(event.get("name") and spec.get("tolerance",.12)>=0,"事件名或容差无效")
        # 已目视标注的持续状态使用原速计时，避免线性对齐把短暂触碰拉成长时间保持。
        ae,be=event.get("source_end"),event.get("target_end")
        if ae is not None or be is not None:
            require(type(ae)==int and a<ae<=A[-1]["frame"]+1 and
                    isinstance(event.get("basis"),str) and event["basis"].strip(),"持续事件需原片范围和画面依据")
            require((b is None and be is None) or (type(b)==type(be)==int and b<be<=B[-1]["frame"]+1),
                    "持续事件需目标范围或留空待核")
            change=None if b is None else (be-b)/target["fps"]-(ae-a)/source["fps"]
            event=dict(event,duration_delta_ms=None if change is None else round(change*1000),origin="视觉标注")
            if change is not None and abs(change)>spec.get("tolerance",.12):
                flags.append(event["name"]+(" 保持时间过短" if change<0 else " 保持时间过长"))
        if b is None:
            flags.append(event["name"]+" 未见对应事件")
            timing.append(dict(event,delta_ms=None))
            continue
        require(type(b)==int and B[0]["frame"]<=b<=B[-1]["frame"],"目标事件越界")
        timing.append(dict(event,delta_ms=round(1000*((b-B[0]["frame"])/target["fps"]-(a-A[0]["frame"])/source["fps"]))))
        if abs((a-A[0]["frame"])/source["fps"]-(b-B[0]["frame"])/target["fps"])>spec.get("tolerance",.12):
            flags.append(event["name"]+" 节拍偏移")
    # 在同一动作链内，顺序不同要单独指出，即使各事件都落在容差内。
    seq=sorted((e for e in timing if e.get("target") is not None),key=lambda e:e["source"])
    if any(x["source"]<y["source"] and x["target"]>y["target"] for x,y in zip(seq,seq[1:])):
        flags.append("动作次序反转，复核接触与反应")
    samples=sorted([v for v in timeline if v["position"] is not None],key=lambda v:-v["position"])
    worst=[]
    for v in samples:
        if all(abs(v["source"]-u["source"])>=.25*source["fps"] for u in worst):worst.append(v)
        if len(worst)==3:break
    return dict(label=spec.get("label","动作对照"),kind=kind,source_sha256=source["sha256"],target_sha256=target["sha256"],
                source_track=ka,target_track=kb,point=primary,anchors=pairs,seconds_delta=offset,
                timeline=timeline,errors=stats,background=[ca,cb],expressions=metrics,events=timing,
                joint_degrees={k:dict(mae=finite(np.mean(r)),count=len(r)) for k,r in joints.items()},
                worst=worst,review=flags,assessable=stats["position"]["coverage"]>=.65,approved=False)
