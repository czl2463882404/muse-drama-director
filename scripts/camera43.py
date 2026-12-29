"""V4.3 摄影排练。单镜内只安排一项主运镜。"""
import re
from pathlib import Path
from functools import lru_cache
from fieldspec import fields, require, words
from en_prompt import assert_english
from world40 import classify

# move -> human direction, expected apparent background motion (x right/y down).
MOVES = {
    "fixed": ("lock the camera", None, 0),
    "push": ("dolly in", "zoom", 1),
    "pull": ("dolly back", "zoom", -1),
    "pan_left": ("pan left", "dx", 1),
    "pan_right": ("pan right", "dx", -1),
    "tilt_up": ("tilt up", "dy", 1),
    "tilt_down": ("tilt down", "dy", -1),
    "track_left": ("track left alongside the subject", "dx", 1),
    "track_right": ("track right alongside the subject", "dx", -1),
    "follow": ("follow from behind", None, 0),
    "lead": ("track backward ahead of the approaching subject", None, 0),
    "arc_left": ("move in a short arc to camera left", None, 0),
    "arc_right": ("move in a short arc to camera right", None, 0),
    "rise": ("raise the camera", "dy", 1),
    "descend": ("lower the camera", "dy", -1),
    "roll_cw": ("roll the image clockwise", "roll", 1),
    "roll_ccw": ("roll the image counterclockwise", "roll", -1),
}
SIZES = ["extreme wide", "wide", "full", "medium wide", "medium", "medium close", "close", "detail"]
HEIGHTS = ["floor", "knee", "waist", "chest", "eye", "high", "overhead"]
SPEEDS = ["still", "slow", "steady", "fast"]
GOALS = {
    "orient": ("pull", "reveal the surrounding space"),
    "follow": ("follow", "keep pace with the subject"),
    "pressure": ("push", "isolate the change in expression"),
    "release": ("pull", "let the distance grow after the reaction"),
    "reaction": ("fixed", "hold on the listener"),
    "reveal": ("fixed", "let the new detail draw the eye"),
    "contact": ("fixed", "show the approach, contact and release in one clear plane"),
    "dialogue": ("fixed", "let the exchange play out"),
}


@lru_cache(maxsize=64)
def examples(goal, move, ratio):
    """只给出索引与依据，第三方正文不进入拍摄请求。"""
    from casebook import search
    signals={"orient":"establishing wide", "follow":"tracking chase", "pressure":"conflict reaction",
             "release":"reaction", "reaction":"reaction reverse", "reveal":"reveal prop",
             "contact":"handoff prop", "dialogue":"dialogue reverse"}
    if goal=="fight":
        rows=search("combat",ratio=ratio,limit=100)
        rows=[r for r in rows if "combat" in r["matched"]]
        rows.sort(key=lambda r:("fantasy" in r["tags"],not r.get("mp4"),-r["score"]))
        rows=rows[:2]
    else:
        query=signals[goal]+" "+move.replace("_"," ")
        rows=search(query,ratio=ratio,curated=True,limit=2)
    return [{k:r[k] for k in ("id","evidence","matched","terms","title","ratio")} for r in rows]


def text(v, key):
    s = assert_english(words(v, key), key)
    require(len(s) <= 180 and '\n' not in s and '\r' not in s, key+" 需要单行短语")
    return s


@lru_cache(maxsize=1)
def fight_methods():
    from fieldspec import load_plan
    return load_plan(Path(__file__).resolve().parents[1]/"assets/v43/fight-methods.json")


def fight_examples(b,move,ratio):
    import action41
    scene=" ".join([b.get("shot",""),b.get("blocking",""),action41.directions(b)])
    fantasy=re.search(r"\b(?:magic|dragon|spell|fantasy|sorcer\w*|xianxia)\b|仙侠|玄幻|魔法|法术",scene,re.I)
    guides=[dict(id="fight-"+m["key"],evidence="writing-guide",matched=["combat",m["key"]],
                 title=m["label"],guide=m["guide"],example=m["example"],ratio=ratio,terms=[])
            for m in fight_methods() if re.search(m["signal"],scene,re.I)]
    if not guides:
        guides=[dict(id="fight-basic",evidence="writing-guide",matched=["combat"],title="交锋全景",
                     guide="先稳住双方位置，标明接触点、反应方向和最后落脚处。",ratio=ratio,terms=[])]
    if fantasy:
        return guides[:1]+examples("fight",move,ratio)[:1]
    return guides[:2]


def propose(b, previous=None):
    """从动作风险和表演需要给出候选，不替用户认领演员或自动签收。"""
    kind = b.get("kind") or classify(b["shot"])
    acting = b.get("acting") or {}
    if kind in ("contact", "fight") or any(e.get("contact") for e in b.get("events", [])):
        goal = "contact"
    elif b.get("reverse"):
        goal = "reaction"
    elif b.get("purpose") in GOALS:
        goal = b["purpose"]
    elif kind == "move":
        goal = "follow"
    elif acting.get("peak"):
        goal = "pressure"
    elif acting.get("listener"):
        goal = "reaction"
    else:
        goal = "dialogue"
    move = GOALS[goal][0]
    start = "medium wide" if goal in ("contact","follow") else "medium"
    link = ("scene" if not previous or b.get("new_scene") else "reverse" if b.get("reverse")
            else "continue" if b.get("continue_action") or (not b.get("cut") and
                  b.get("bind", [None])[0] == previous.get("bind", [None])[0]) else "cut")
    lens = dict(goal=goal, subject=b.get("subject",""), move=move,
                speed="still" if move=="fixed" else "slow" if move=="push" else "steady",
                height="eye", start=start, end="close" if move=="push" else start,
                axis="A", travel="none", link=link, focus=b.get("subject",""),
                checked=False, basis="", anchors=[], environment="", avoid=[])
    if link=="continue" and previous.get("lens"):
        prev=previous["lens"]
        lens.update(start=prev["end"],height=prev["height"],axis=prev["axis"],travel=prev["travel"])
        if goal!="contact":
            lens.update(move=prev["move"],speed=prev["speed"],end=prev["end"])
    return lens


def seconds(v, length, name):
    require(type(v) in (float,int) and 0 <= v < length, name+" 必须是拍内秒数")


def validate(l, length):
    fields(l, "goal subject move speed height start end axis travel link focus rack peak environment avoid "
              "anchors basis checked bridge open close forbid replace_camera distance references", "lens")
    for key, allowed in (("goal",GOALS),("move",MOVES),("speed",SPEEDS),("height",HEIGHTS),
                         ("start",SIZES),("end",SIZES),("axis",("A","B","neutral")),
                         ("travel",("left","right","toward","away","none")),
                         ("link",("scene","cut","reverse","continue","bridge"))):
        require(isinstance(l.get(key),str) and l[key] in allowed, "lens."+key+" 请选一个有效值")
    for key in ("subject","focus"):
        text(l.get(key),key)
    for k in ("open","close","environment","bridge","distance"):
        if l.get(k):text(l[k],k)
    if "replace_camera" in l:require(type(l["replace_camera"]) is bool,"replace_camera 必须为布尔值")
    if "checked" in l:require(type(l["checked"]) is bool,"checked 必须为布尔值")
    refs=l.get("references",{})
    fields(refs,"front profile wardrobe detail place","references")
    for role,key in refs.items():
        require(isinstance(key,str) and key in l.get("anchors",[]),"摄影参考必须列入 anchors")
    for k in ("avoid","anchors","forbid"):
        v=l.get(k,[])
        require(isinstance(v,list) and all(isinstance(x,str) and x.strip() for x in v)
                and len(set(v))==len(v),k+" 需不重复的文本列表")
    for v in l.get("avoid",[]):text(v,"avoid")
    require(set(l.get("forbid",[]))<=set(MOVES), "未知禁用运镜")
    require(l["move"] not in l.get("forbid",[]),"主运镜与禁用列表冲突")
    require((l["move"]=="fixed")== (l["speed"]=="still"), "固定机位必须配 still，移动镜头须有速度")
    if l["link"]=="bridge":text(l.get("bridge"),"过轴或变向依据")
    if "rack" in l:
        r=l["rack"]
        fields(r,"to at duration","rack")
        text(r.get("to"),"转焦终点")
        seconds(r.get("at"),length,"转焦起点")
        require(r["to"]!=l["focus"] and type(r.get("duration")) in (int,float)
                and 0<r["duration"]<=length-r["at"]+.0001,"转焦目标相同或超出本拍")
    if "peak" in l:
        fields(l["peak"],"at cue","peak")
        seconds(l["peak"].get("at"),length,"情绪峰值")
        text(l["peak"].get("cue"),"可见反应")


def instructions(l):
    subject=l["subject"]
    opening=f"Frame {subject} in a {l['start']} shot at {l['height']} level. Focus on {l['focus']}."
    if l.get("open"):opening+=" "+l["open"]
    travel={"none":"","left":"Screen movement right to left.","right":"Screen movement left to right.",
            "toward":"The subject approaches camera.","away":"The subject moves away from camera."}
    move=MOVES[l["move"]][0]
    speed="" if l["speed"]=="still" else f" at a {l['speed']} pace"
    parts=[opening, f"To {GOALS[l['goal']][1]}, {move}{speed}.",travel[l["travel"]]]
    if l.get("distance"):parts.append(l["distance"])
    if l["link"]=="continue":parts.append("Maintain the previous camera side and motion.")
    if l["link"]=="reverse":parts.append("Use the matching reverse angle on the same side of the line.")
    if l.get("bridge"):parts.append(l["bridge"])
    if l.get("rack"):
        r=l["rack"]
        parts.append(f"At +{r['at']:g}s shift focus to {r['to']} over {r['duration']:g}s.")
    if l.get("peak"):
        r=l["peak"]
        parts.append(f"At +{r['at']:g}s: {r['cue']}.")
    parts.extend([l.get("environment"),f"End in a {l['end']} shot.",l.get("close")])
    avoid=l.get("avoid",[])+[MOVES[k][0] for k in l.get("forbid",[])]
    if avoid:parts.append("Avoid: "+", ".join(avoid)+".")
    return opening," ".join(filter(None,parts))


def review(data):
    shots=[];issues=[];pending=[];prev=None
    for i,b in enumerate(data["beats"]):
        def problem(note):
            issues.append(dict(code="摄影排练",start=b["start"],end=b["end"],note=note,
                               fix="重新安排机位或在动作落稳后切镜，再核对首尾画面",severity="中",source="摄影规则"))
        l=b.get("lens")
        if not l or (isinstance(l,dict) and not l.get("checked") and
                     (not l.get("subject") or not l.get("focus"))):
            pending.append(i);shots.append(None);prev=None
            continue
        validate(l,b["end"]-b["start"])
        if l.get("checked") is not True or not isinstance(l.get("basis"),str) or not l["basis"].strip():
            pending.append(i)
        if b.get("original_camera") and l.get("replace_camera") is not True and re.search(
                r"\b(?:track|follow|push|roll|pan|swing|dolly|pull|tilt|zoom|orbit|arc|lock|static|fixed)\w*\b|推镜|摇镜|固定机位",
                b["original_camera"],re.I):
            problem("原机位已指定运动，先统一再确认 replace_camera")
        if b.get("reverse") and l["link"]!="reverse":problem("反打标记不一致")
        if b.get("continue_action") and l["link"]!="continue":problem("续拍标记不一致")
        if i==0 and l["link"]!="scene":problem("首拍应建立场景")
        if i and b.get("new_scene") and l["link"]!="scene":problem("换场必须重建空间")
        if i and l["link"]=="scene" and not (b.get("new_scene") or b.get("jump")):
            problem("未记录换场，不能重置轴线")
        if i and (data["beats"][i-1].get("hold") or
                  (b.get("unit") and b["unit"]==data["beats"][i-1].get("unit"))) and l["link"]!="continue":
            problem("受保护动作尚未结束，不能切镜")
        if prev and l["link"]!="scene":
            if prev["axis"]!=l["axis"] and "neutral" not in (prev["axis"],l["axis"]) and l["link"]!="bridge":
                problem("无过渡依据的越轴")
            if l["link"]=="continue":
                if prev["end"]!=l["start"] or prev["height"]!=l["height"]:problem("续拍景别或高度不接")
                if any(prev[k]!=l[k] for k in ("travel","speed","move")):problem("续拍方向、主运镜或速度突变")
                if prev.get("rack",{}).get("to",prev["focus"])!=l["focus"]:problem("续拍焦点未继承")
        kind=b.get("kind") or classify(b["shot"])
        contact=kind in ("fight","contact") or any(e.get("contact") for e in b.get("events",[]))
        if contact and (l["speed"]=="fast" or l["move"].startswith(("arc","roll"))):
            problem("接触中快速运动或环绕会遮住受力点")
        if kind=="fight" and l["start"] in ("close","detail"):
            problem("交锋缺少双方站位，先补全景或把局部特写独立标为接触")
        if contact and l.get("rack") and not l.get("bridge"):
            problem("交互中的转焦需说明接触点如何保持可见")
        if l["link"]=="continue" and b.get("cut"):problem("切点与连续拍冲突")
        if l["move"] in ("push","pull"):
            delta=SIZES.index(l["end"])-SIZES.index(l["start"])
            if delta*MOVES[l["move"]][2]<0 and not l.get("bridge"):
                problem("推拉与结束景别相反，需交代人物相对运动")
        start,body=instructions(l)
        matches=[]
        if data.get("camera_examples",False):
            matches=(fight_examples(b,l["move"],data.get("ratio")) if kind=="fight" else
                     examples(l["goal"],l["move"],data.get("ratio")))
        shots.append(dict(beat=i,bind=b.get("bind"),opening=start,direction=body,lens=l,examples=matches,
                          recommended=propose(b)["move"],strategy="protect" if contact else "normal"))
        prev=l
    return shots,issues,pending
