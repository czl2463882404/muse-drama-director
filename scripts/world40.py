"""小型状态账本、导演排练和有保护边界的生成分段。无需 OpenCV。"""
from copy import deepcopy
import json
import math
import re

PERSON = "zone facing face hair pose left right clothes damage injury emotion holds constraint wrist_span gaze".split()
PROP = "color shape material intact holder hand location last_seen".split()
STAGE = "open connects side axis light".split()
ACTING = "from trigger intensity eyes mouth hands breath weight pressure listener pace stress pause peak".split()
CHECKS = ["关键接触部位、受力帧、听者反应、释放与后果回指","障碍前后景、头肩与手臂的可通行范围","身份与人数、发型服装、伤势","手指、两腕限制与道具来源","门槛两侧、视线、轴线、光向",
          "预备、接触、受力、释放、重力、惯性与落稳","表演、呼吸、重音、听者与停顿",
          "声源、口型、拟音、底声、静默、字幕","信息差、反转时机、收尾悬念"]
PATTERNS = [
    ("fight",r"\b(?:punch\w*|kick\w*|lunge\w*|attack\w*|disarm\w*|strik\w*|fight\w*|slams?|baton|stunt\w*|wrestl\w*)\b|打斗|挥拳|踢|袭击|夺棍"),
    ("contact",r"\b(?:grabs?|grips?|shoves?|cuff\w*|grasp\w*|releases?|shatter\w*|smash\w*|collid\w*|intercept\w*|catch\w*|hands? over)\b|抓|铐|推倒|握|松手|交接|撞"),
    ("move",r"\b(?:runs?|walk\w*|steps?|enters?|slides?|turns?|opens?|raises?|push\w*|drops?|swings?)\b|走|跑|进门|开门|转身|举起")]
LIMIT = dict(fight=7,contact=8,move=12,reverse=12,dialogue=30)


def classify(text):
    # 台词中的威胁不等于画面发生搏斗。
    text = re.sub(r'"[^"]*"|“[^”]*”',"",text)
    return next((k for k,p in PATTERNS if re.search(p,text,re.I)),"dialogue")


def segment(beats):
    groups = []
    for i,b in enumerate(beats):
        kind = b.get("kind") or classify(b.get("shot",""))
        start,end = b["start"],b["end"]
        if end<=start or start<0 or (i and abs(start-beats[i-1]["end"])>.001):
            raise ValueError("分拍必须连续、正时长")
        if b.get("reverse") and kind=="dialogue":
            kind = "reverse"
        locked = i and (beats[i-1].get("hold") or
                        (b.get("unit") and b.get("unit")==beats[i-1].get("unit")))
        if locked and (b.get("reverse") or b.get("new_scene")):
            raise ValueError("受保护动作内有反打或换场，请先找到落稳点")
        if kind not in LIMIT:
            raise ValueError(f"未知动作类型 {kind}")
        cap = LIMIT[kind]
        if groups and locked:
            g=groups[-1]
            g["end"]=end
            g["limit"]=min(g["limit"],cap)
            g["beats"].append(i)
        else:
            groups.append(dict(start=start,end=end,limit=cap,beats=[i],cut=b.get("reverse") or b.get("new_scene")))
    # 动态规划，优先少发请求，在同等请求数下尽量用满前一段，避免不足四秒。
    cost={len(groups):(0,0,[])}
    for i in reversed(range(len(groups))):
        best=None
        cap=30
        for j in range(i,len(groups)):
            g=groups[j]
            cap=min(cap,g["limit"])
            length=round(g["end"]-groups[i]["start"],5)
            if j>i and (g["cut"] or length>cap):
                break
            if length>30:
                raise ValueError("不可切动作超过模型 30 秒上限，需在落稳点重排")
            n,short,tail=cost[j+1]
            item=dict(start=groups[i]["start"],end=g["end"],seconds=max(4,math.ceil(length)),limit=cap,
                      beats=[v for group in groups[i:j+1] for v in group["beats"]],
                      handle=round(max(4,math.ceil(length))-length,5),review=length>cap)
            score=(n+1,short+max(0,4-length),-length,[item]+tail)
            if best is None or score[:3]<best[:3]:
                best=score
        cost[i]=(best[0],best[1],best[3])
    return cost[0][2]


def rehearsal(clips, target):
    from action41 import suggestions
    rows=[]
    for item in clips:
        c=item["clip"]
        beats=[dict(start=a,end=z,shot=b.get("shot",""),line=b.get("line",""),
                    acting=b.get("acting",""),fx=b.get("fx","")) for b,(a,z) in zip(c["beats"],item["times"])]
        for beat in beats:
            beat["attention"]=suggestions(beat["shot"],beat["line"])
        rows.append(dict(id=c["id"],beats=beats,suggest=segment(beats),join=c.get("join","auto"),
                         references=c.get("refs",[]),check=CHECKS))
    (target/"director40.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),"utf8")
    return "director40.json"


def ledger(beats,initial=None):
    world=deepcopy(initial or {})
    rows,issues=[],[]
    seen={}
    known=set()
    def flag(code, note, fix, level="高"):
        issues.append(dict(code=code,start=b["start"],end=b["end"],note=note,fix=fix,severity=level,
                           confidence="中",source="状态规则 · "+b.get("source","未复核"),
                           evidence=b.get("evidence",[b["start"]])))
    for i,b in enumerate(beats):
        if b["end"]<=b["start"] or (i and b["start"]<beats[i-1]["end"]-.001):
            raise ValueError("世界状态时间顺序冲突")
        if b.get("jump") and not b.get("basis"):
            flag("跳时无依据","缺少时间跳跃依据","补场记或过场镜头")
        if b.get("jump") and b.get("basis"):
            seen.clear()
        def change(key):
            patches=b.get(key,{})
            for name,patch in patches.items():
                entity=world.setdefault(name,{})
                for field,val in patch.items():
                    if val is None or val=="?":
                        continue
                    path=name+"."+field
                    old=entity.get(field)
                    reason=b.get("causes",{}).get(path)
                    jump=b.get("jump") and b.get("basis")
                    if field=="holder" and val and not old and i and not reason and not jump:
                        flag("持物来源",f"{name} 首次由 {val} 持有，未见领取或拾取","补交接、画外依据或明确跳时","中")
                    if old is not None and old!=val:
                        if field=="zone" and b.get("barrier") and not jump:
                            # 同一状态补丁没有事件先后，必须在此前独立记录开门。
                            if barrier_open is not True:
                                flag("阻隔越界",f"{name} 从 {old} 到 {val}，{b['barrier']} 未见开启","保持身体在原侧或先展示通行")
                        if not reason and not jump:
                            flag("状态跳变",f"{path} 从 {old} 到 {val}，没有动作依据","补动作、明确跳时或记录画外证据")
                    entity[field]=val
        barrier_open=world.get(b.get("barrier"),{}).get("open")
        change("enter")
        barrier_open=world.get(b.get("barrier"),{}).get("open")
        start=deepcopy(world)
        for event in b.get("events",[]):
            k=event.get("once")
            if k and k in seen:
                flag("完成动作重复",f"{k} 前次在 {seen[k]} 秒完成","保留一次越过地标的动作，反打从动作结果开始")
            if k:
                seen[k]=b["end"]
            for fact in event.get("requires",[]):
                if fact not in known:
                    flag("信息提前",fact+" 尚未揭示","校对信息差与反转顺序")
            known.update(event.get("reveals",[]))
            actor=world.get(event.get("actor"),{})
            if actor.get("constraint") and (event.get("free") or
                    event.get("span",0)>actor.get("wrist_span",math.inf)):
                flag("受限动作",str(actor["constraint"])+" 与动作要求冲突","同框确认两腕、余量与解除动作")
            if "reach" in event and "distance" in event and event["distance"]>event["reach"]:
                flag("超出可达范围","目标距离超过声明的伸手范围","补走位或缩短距离，复核透视与尺度")
            if event.get("airborne") and event.get("gravity") and event.get("acceleration"):
                g,acc=event["gravity"],event["acceleration"]
                if len(g)!=len(acc) or not g:
                    raise ValueError("重力与加速度必须在同一坐标系")
                if not event.get("other_force") and sum(x*y for x,y in zip(g,acc))<=0:
                    flag("离手轨迹","声明的自由飞行加速度与重力不符","核对抛物线、摄影机运动和其他支撑","中")
            if event.get("contact"):
                phases=event.get("phases",[])
                if phases!=["prepare","touch","force","release","settle"]:
                    flag("接触链待核",str(phases),"复看接触前后三到五帧，检查支点、受力与回落","中")
                if event.get("force") and event.get("response") and sum(a*z for a,z in zip(event["force"],event["response"]))<0:
                    flag("受力方向", "同一坐标系中受力与初始响应相反","复核支撑、反作用力和镜头朝向","中")
        change("exit")
        occupied={}
        for name,prop in world.items():
            if prop.get("holder") and prop.get("hand") in ("left","right"):
                who=world.get(prop["holder"],{})
                slot=(prop["holder"],prop["hand"])
                if occupied.setdefault(slot,name)!=name or who.get(prop["hand"]) not in (None,name):
                    flag("手部占用",name+" 与当前手部状态冲突","复核换手或先释放原物")
        if i and rows[-1].get("axis") and b.get("axis") and rows[-1]["axis"]!=b["axis"] and not b.get("axis_basis"):
            flag("轴线变化","机位换侧，缺越轴依据","补中性机位或可见绕行","中")
        rows.append(dict(**b,before=start,after=deepcopy(world)))
    return rows,issues


def performance(data):
    fields={"trigger":"On","eyes":"Eyes","mouth":"Mouth","hands":"Hands","breath":"Breath",
            "weight":"Weight","pressure":"Pressure","listener":"Listener","pace":"Pace",
            "stress":"Emphasize","pause":"Pause","peak":"Peak"}
    return " ".join(f"{label}: {data[k]}." for k,label in fields.items() if data.get(k))
