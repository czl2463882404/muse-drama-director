"""低显存单镜摄影检查。采用画面中可观测的运动代理量。"""
import math
import cv2
import numpy as np
from fieldspec import fields, require, words, load_plan
from measure40 import frames, region, issue, metadata
from kinematics42 import camera, finite
from camera43 import MOVES, validate


def sample(video, first, end, excludes, regions):
    previous=None
    for n,frame in frames(video,range(first,end)):
        gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        ratio=min(1,480/max(gray.shape))
        x=cv2.resize(gray,None,fx=ratio,fy=ratio,interpolation=cv2.INTER_AREA)
        mask=np.full(x.shape,255,np.uint8)
        for box in excludes:
            region(mask,box)[:]=0
        step=camera(previous,x,mask,require_border=True)
        change=float(cv2.absdiff(previous,x).mean()) if previous is not None else 0
        previous=x
        sharp=[]
        for box in regions:
            roi=region(x,box)
            require(min(roi.shape)>=10,"焦点选区在缩略图上过小")
            sharp.append(finite(cv2.Laplacian(roi,cv2.CV_32F).var()))
        yield n,step,change,sharp


def focus(samples, spec, fps):
    scores=np.asarray([s[3] for s in samples])
    span=max(2,min(round(.15*fps),len(samples)//4))
    start=np.median(scores[:span],axis=0)
    end=np.median(scores[-span:],axis=0)
    record=dict(before=start.tolist(),after=end.tolist(),frame=None)
    if len(samples)<8 or min(start[0],end[1])<4:
        return record,"转焦纹理不足"
    # Each ROI must change against its own baseline, not only against the other ROI.
    if end[0]>.76*start[0] or start[1]>.76*end[1]:
        return record,"未见两选区清晰度相反变化"
    criteria=(scores[:,0]<(start[0]+end[0])/2)&(scores[:,1]>(start[1]+end[1])/2)
    for k in range(len(criteria)-span+1):
        if criteria[k:k+span].all():
            record["frame"]=samples[k][0]
            break
    if record["frame"] is None:return record,"转焦未稳定"
    t=(record["frame"]-samples[0][0])/fps
    if not spec["at"]-.15<=t<=spec["at"]+spec["duration"]+.15:
        return record,"转焦时机偏离"
    return record,None


def measure(video,meta,s):
    fields(s,"id first end lens film_sha256 exclude focus_regions observed_peak basis bind", "摄影检查")
    label=words(s.get("id"),"id")
    a,b=s["first"],s["end"]
    fps=meta["fps"]
    require(type(a)==type(b)==int and 0<=a<b<=meta["frames"],"检查帧越界或非整数")
    require(b-a<=math.ceil(30*fps),"请按单镜检查，每次至多 30 秒")
    require(s.get("film_sha256")==meta["sha256"],"检查表与视频版本不符，重标实际帧")
    lens=s["lens"]
    validate(lens,(b-a)/fps)
    move=lens["move"]
    masks=s.get("exclude",[])
    boxes=s.get("focus_regions",[])
    require(isinstance(boxes,list) and (not boxes or (len(boxes)==2 and "rack" in lens and boxes[0]!=boxes[1])),
            "转焦检查需要两个不同的稳定选区")
    require(isinstance(masks,list),"遮挡排除区需要列表")
    for box in masks+boxes:
        require(isinstance(box,list) and len(box)==4 and all(type(n) in (int,float) for n in box),"无效归一化选区")
    rows=list(sample(video,a,b,masks,boxes))
    require(len(rows)==b-a,"解码帧不全")
    hits=sorted({n for n in meta.get("cuts",[]) if a<n<b} |
                {n for n,step,change,_ in rows if change>45 and not step})
    steps=[r[1] for r in rows if r[1]]
    coverage=len(steps)/max(1,len(rows)-1)
    evidence={a,(a+b-1)//2,b-1}
    flags=[]
    stats=dict(id=label,first=a,end=b,move=move,lens=lens,coverage=finite(coverage),
               valid=len(steps),flags=flags,approved=False,overview=None,observed_peak=None)
    if hits:
        flags.append("镜内出现切点候选，需分开测量")
        evidence.update(hits[:3])
    if len(steps)<5 or coverage<.65:
        flags.append("背景可用帧不足，无法判定机位")
    if not flags:
        totals={k:finite(sum(x[k] for x in steps)) for k in ("dx","dy","zoom","roll")}
        stats["overview"]=totals
        # Background drift is measured in image fractions. Roll is in degrees.
        _,axis,sign=MOVES[move]
        if move=="fixed":
            path=np.cumsum([[r[k] for k in ("dx","dy","zoom","roll")] for r in steps],axis=0)
            if np.abs(path[:,:3]).max()>.06 or np.abs(path[:,3]).max()>4:
                flags.append("固定机位出现累计漂移")
        elif axis:
            progress=totals[axis]*sign
            travel=sum(abs(x[axis]) for x in steps)
            threshold=3 if axis=="roll" else .025
            stats.update(rate=finite(progress*fps/(b-a)),consistency=finite(progress/max(travel,1e-8)))
            if travel>=threshold and abs(stats["consistency"])<.45:flags.append("轨迹反复，方向不稳定，需看固定地标")
            elif progress < -threshold:flags.append("背景运动与计划方向相反")
            elif progress<threshold:flags.append("主运镜不明显")
            if progress>threshold:
                rate=stats["rate"]
                low,high=(2,20) if axis=="roll" else (.025,.20)
                if (lens["speed"]=="fast" and rate<low) or (lens["speed"]=="slow" and rate>high):
                    flags.append("运动速率与节奏要求不符")
        else:
            flags.append("跟拍或弧线需结合前景人物与视差复核")
        if not masks:stats["foreground_note"]="未排除前景，可能受演员动作影响"
        for ban in lens.get("forbid",[]):
            _,k,sense=MOVES[ban]
            if k and sense*totals[k]>(5 if k=="roll" else .08):
                flags.append("出现禁用方向的画面运动 "+ban)
            elif k is None:
                flags.append("禁用机位需目视核对 "+ban)
    if "rack" in lens:
        if not boxes or hits:flags.append("转焦缺可靠选区，复核焦点交接")
        else:
            result,warn=focus(rows,lens["rack"],fps)
            stats["focus"]=result
            if result["frame"] is not None:evidence.add(result["frame"])
            if warn:flags.append(warn)
    if "peak" in lens:
        observed=s.get("observed_peak")
        if observed is None:flags.append("未标实际情绪峰值，需看实片")
        else:
            require(type(observed)==int and a<=observed<b and isinstance(s.get("basis"),str)
                    and s["basis"].strip(),"情绪标注需要实帧和目视依据")
            stats.update(observed_peak=observed,basis=s["basis"],
                         peak_delta_ms=round(((observed-a)/fps-lens["peak"]["at"])*1000))
            evidence.add(observed)
            if abs(stats["peak_delta_ms"])>200:flags.append("目视标注的情绪峰值偏移")
    elif "observed_peak" in s:raise ValueError("先给出预定情绪节拍")
    stats["evidence"]=sorted(evidence)
    stats["review"]="核对景别、视线、轴线、主体清晰度、接触与空间，二维运动无法证明三维机位"
    stats["action"]=("重选背景地标或拆开切点，暂不补拍" if not stats["overview"] else
                     "锁定机位，检查边缘地标和前景遮挡" if any("漂移" in f for f in flags) else
                     "重看首尾构图与焦点时刻，优先调整切点" if flags else "结合原片目视复核")
    return stats


def inspect(video,meta,checks):
    require(isinstance(checks,list) and checks,"需要单镜摄影检查表")
    rows=[];issues=[];seen=set()
    fps=meta["fps"]
    for s in checks:
        r=measure(video,meta,s)
        require(r["id"] not in seen,"摄影检查 id 重复")
        seen.add(r["id"])
        rows.append(r)
        if r["flags"]:
            issues.append(issue("摄影复核",r["first"]/fps,r["end"]/fps,
                           r["id"]+" · "+"，".join(r["flags"]),
                           "检查首尾地标和实际焦点。先修切点或改为固定机位，必要时单镜补拍。",
                           source="摄影测量",confidence="低" if not r["overview"] else "中",
                           evidence=[n/fps for n in r["evidence"]]))
    return rows,issues


def bind_checks(cfg):
    """用剪辑后实帧绑定已审分拍，不从计划时长猜成片切点。"""
    from director40 import plan
    fields(cfg, "project plan ranges", "摄影绑定")
    project=load_plan(cfg["project"])
    require(not project.get("camera_checks"),"使用未绑定的原工程，避免覆盖旧复核")
    result=plan(load_plan(cfg["plan"]))
    require(result["ready"] and result["camera"],"请先完成摄影排练")
    lookup={}
    for item in result["camera"]:
        key=item["bind"]
        require(isinstance(key,list) and len(key)==2 and isinstance(key[0],str)
                and type(key[1])==int and tuple(key) not in lookup,"无效或重复的原稿分拍")
        lookup[tuple(key)]=item
    meta=metadata(project["film"])
    checks=[];ids=set()
    require(isinstance(cfg["ranges"],list) and cfg["ranges"],"需要至少一个实拍区间")
    for row in cfg["ranges"]:
        fields(row,"id bind first end exclude focus_regions observed_peak basis","实拍区间")
        key=row.get("bind")
        require(isinstance(key,list) and len(key)==2 and isinstance(key[0],str)
                and type(key[1])==int and tuple(key) in lookup,"原稿分拍不存在")
        a,b=row["first"],row["end"]
        require(type(a)==type(b)==int and 0<=a<b<=meta["frames"],"片段帧号无效")
        name=words(row.get("id"),"实拍区间编号")
        require(name not in ids,"实拍区间编号重复")
        ids.add(name)
        lens=lookup[tuple(key)]["lens"]
        validate(lens,(b-a)/meta["fps"])
        checks.append(dict(row,lens=lens,film_sha256=meta["sha256"]))
    return dict(project,camera_checks=checks)
