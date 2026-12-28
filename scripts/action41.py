"""跨镜动作与结果核对。脚本事实由导演提供，画面证据按成片帧号绑定。"""
import re
from fieldspec import require

STEPS = ("prepare", "touch", "force", "reaction", "release", "settle")
PARTS = {
    "finger": r"\b(?:finger|fingers|fingertip|thumb|pinky|knuckle)s?\b|手指|拇指|食指|中指|尾指",
    "wrist": r"\bwrist[s]?\b|手腕|腕部",
    "ankle": r"\bankles?\b|脚踝",
    "shoulder":r"\bshoulders?\b|肩膀|肩部|[左右]肩",
}
DAMAGE=r"\b(?:broke|broken|fractured?|dislocated|sprained|twisted|injured|bandaged|crushed)\b|掰断|骨折|扭伤|受伤|包扎"


def anatomy(text):
    return {part for part,pattern in PARTS.items() if re.search(pattern,text,re.I)}


def damage_claims(text):
    return sorted(anatomy(text)) if re.search(DAMAGE,text,re.I) else []


def suggestions(shot,line=""):
    items=[]
    if re.search(r"\b(?:grab\w*|grip\w*|clamp\w*|wrist|strike|punch|kick|intercept\w*|yank\w*)\b|抓住|抓腕|掰|接住|撞击|夺棍",shot,re.I):
        items.append("接触")
    if re.search(r"\b(?:bars|railings?|fence|grille|gate|glass partition)\b|隔栏|铁栏|栅栏|玻璃隔断",shot,re.I):
        items.append("遮挡")
    if damage_claims(shot+" "+line):
        items.append("伤势回指")
    return items


def validate(data,rows,meta=None,subtitles=()):
    # 每条动作跨越一个或多个镜头。拍前需要动作设计，成片必须用真实帧替换。
    fps=meta["fps"] if meta else None
    issues=[]; links={}; traces=[]; continuity={}
    def add(row,code,why,fix,frames=(),level="高"):
        evidence=[v/fps for v in frames if fps and type(v)==int and 0<=v<meta["frames"]]
        issues.append(dict(code=code,start=row["start"],end=row["end"],note=why,fix=fix,
                           confidence="中",severity=level,source="动作依据核对",
                           evidence=evidence or row.get("evidence") or [row["start"]]))
    for row in rows:
        if meta:
            require(0<=row["start"]<row["end"]<=meta["frames"]/fps+.001,"动作区间超出实片")
        events=row.get("events",[])
        detected=suggestions(row.get("shot",row.get("action","")),row.get("line",""))
        if row.get("jump") and row.get("basis"):
            continuity.clear()
        for place,occupants in row.get("background",{}).items():
            require(isinstance(occupants,list) and len(set(occupants))==len(occupants),"背景在场者须为不重复的 ID 数组")
            if place in continuity and set(occupants)!=continuity[place] and not row.get("background_basis",{}).get(place):
                add(row,"背景人员跳变",place+" 的在场者发生变化","复核前一镜落点和进出动作，未入画处不填")
            continuity[place]=set(occupants)
        for ref in row.get("reference_review",[]):
            if ref.get("approved") is not True or not ref.get("basis"):
                add(row,"参考图未通过","缺少合格参考及遮挡依据","标记主体与前景的关系，换用通过复核的单人图")
            if ref.get("file"):
                from pathlib import Path
                from measure40 import digest
                path=Path(ref["file"])
                if not path.is_file() or digest(path)!=ref.get("sha256"):
                    add(row,"参考图已变","引用图片缺失或校验值改变","重新验图，不能继承旧结论")
        explicit=data.get("version") in ("4.1","4.2","4.3") and row.get("kind") in ("contact","fight")
        if ("接触" in detected or explicit) and not any(e.get("contact") for e in events) and not row.get("contact_exemption"):
            add(row,"接触未拆解","动作文本包含明显的身体接触","登记动作事件或写明误判原因")
        if row.get("barrier") or "遮挡" in detected or row.get("occlusion"):
            spec=row.get("occlusion",{})
            if not isinstance(spec.get("fixed"),list) or not spec["fixed"] or not isinstance(spec.get("allowed"),list) or not spec.get("reference"):
                add(row,"遮挡缺依据","缺前后景、可通过部位或参考图检查记录","登记 fixed、allowed、reference，分开核对头、肩与手")
            else:
                fixed=set(spec["fixed"]);allowed=set(spec["allowed"])
                if meta and not isinstance(spec.get("crossed"),list):
                    add(row,"遮挡观察缺失","未记录画面中实际通过的部位","复核画面后填写 crossed，未通过填空数组")
                if fixed&allowed or set(spec.get("crossed") or [])-allowed:
                    add(row,"局部越界","实际越过或声明允许的部位与禁入范围冲突","局部锁定前景结构，检查关键帧")
                if meta and not spec.get("verified_frames"):
                    add(row,"遮挡待复看","没有成片遮挡证据帧","检查遮挡前、遮挡中和离开后的画面")
                if meta and spec.get("verified_frames"):
                    points=spec["verified_frames"]
                    if len(set(points))<3 or not all(type(f)==int and row["start"]<=f/fps<row["end"] for f in points):
                        add(row,"遮挡证据无效","证据不足或帧号跨出所审区间","至少给出三个不同的区间内帧号")
        for e in events:
            if not e.get("contact"):
                continue
            key=e.get("id")
            if not isinstance(key,str) or not key.strip() or any(not isinstance(e.get(k),str) or not e[k].strip() or e[k] in ("?", "unknown") for k in ("actor","target","part","side","result")):
                add(row,"接触信息不足","只有阶段名称不能证明动作成立","补 id、actor、target、part、side、result")
                continue
            require(key not in links,"重复的动作编号 "+key)
            links[key]=(row,e)
            design=e.get("beats",{})
            missing=[k for k in STEPS if not isinstance(design.get(k),str) or not design[k].strip()]
            if missing or len(set(str(design.get(k)).strip().lower() for k in STEPS))<len(STEPS):
                add(row,"动作缺拍","缺失或重复的接触阶段 "+", ".join(missing),"分开描述准备、触碰、受力、反应、释放、结果")
            focus=anatomy(str(design.get("force","")))
            if e["part"] in PARTS and e["part"] not in focus:
                add(row,"接触部位冲突","标注部位与受力描述不一致","不要用握腕代替指部动作")
            if not meta:
                continue
            marks=e.get("frames",{})
            chain=[marks.get(k) for k in STEPS]
            if not all(type(f)==int and row["start"]<=f/fps<row["end"] and f<meta["frames"] for f in chain):
                add(row,"接触缺帧","成片缺少可定位的阶段证据","逐项写入成片帧号，未知不可签收",chain)
                continue
            traces.append(dict(id=key,frames=chain,points=design))
            if any(a>=b for a,b in zip(chain,chain[1:])):
                add(row,"接触先后","受力、反应、释放或结果先后错误或重复用帧","检查剪辑点和动作因果",chain)
            if e.get("visible_part")!=e["part"] or e.get("visible_side")!=e["side"]:
                add(row,"部位待核","受力部位或左右侧未在实片中核实","核对可见接触点，必要时补特写",chain[1:4])
            if chain[3]-chain[2]>e.get("reaction_limit",round(.45*fps)) and not e.get("delay_reason"):
                add(row,"反应偏晚","受力与反应间隔过长","修剪无动机等待或登记有意延迟",chain[2:4],"中")
            if e.get("source") not in ("visual","human") or not e.get("basis"):
                add(row,"待视觉复核","需要实际观察及判断依据","记录目视证据，不从动作名推断",chain)
    paid=set()
    for row in rows:
        for effect in row.get("consequences",[]):
            link=links.get(effect.get("from"))
            if not link:
                add(row,"后果缺来源","后续结果没有对应动作","绑定之前的动作编号")
                continue
            prev,e=link
            paid.add(effect["from"])
            if prev["end"]>row["start"] or any(effect.get(k)!=e[k] for k in ("target","side","part","result")):
                add(row,"动作与后果不符","后续角色、左右侧、部位、结果或时间和前镜冲突","对照接触特写与后续台词、包扎或破损",list(e.get("frames",{}).values()))
            if meta and not (type(effect.get("frame"))==int and row["start"]<=effect["frame"]/fps<row["end"]):
                add(row,"结果缺证据","未提供后续实拍证据","标明结果出现的画面帧")
    for key,(prev,e) in links.items():
        if e.get("followup") and key not in paid:
            add(prev,"结果未兑现","动作承诺后续交代，但未提供对应结果","补后果镜头或明确省略依据")
    for cue in (list(subtitles)+list(rows)) if meta else rows:
        text=cue.get("text",cue.get("line","")+" "+cue.get("shot","")+" "+cue.get("action",""))
        for k in damage_claims(text):
            relevant=[r for r in rows if r["start"]<cue["end"] and r["end"]>cue["start"]]
            if not any(any(c.get("part")==k for c in r.get("consequences",[])) or r.get("offscreen_basis") for r in relevant):
                add(cue,"台词后果待核","受伤部位未回指动作 "+k,"把该处结果关联前镜，若是转述或场外事件则记录依据")
    for row in rows:
        if row.get("voice_mode")=="internal" and row.get("speaking_mouth") is not False:
            add(row,"旁白口型待核","内心独白画面可能露出说话口型","切眼神、地标或听者反应")
    return issues,traces


def directions(row):
    lines=[]
    for e in row.get("events",[]):
        if e.get("contact") and e.get("beats"):
            lines.append(" ".join(str(e["beats"][key]).strip().rstrip(".")+"." for key in STEPS if e["beats"].get(key)))
    return " ".join(lines)
