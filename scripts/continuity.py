"""显式跟踪再次入画的状态。只校验结构化声明，不推断画面内容。"""
from datetime import date
from urllib.parse import urlsplit

from fieldspec import fields, names, optional, require, words


def validate_track(key, track):
    if "anchor" not in track and "transitions" not in track:
        return
    words(track.get("anchor"), key + ".anchor")
    paths = track.get("transitions")
    variants = track["variants"]
    require(isinstance(paths, dict) and paths.keys() == variants.keys(),
            f"{key} transitions 需列出所有版本，终态用空数组")
    for name, targets in paths.items():
        for target in names(targets, key):
            require(target in variants and name != target, f"{key} 无效转换 {name} → {target}")


def focus(beat, visible, tracks, current, where, labels, english):
    shown = beat.get("focus", {})
    require(isinstance(shown, dict), where + ".focus 应为状态映射")
    phrases = []
    for key, value in shown.items():
        require(key in visible and "anchor" in tracks[key], f"{where} {key} 需在 track 并配置 anchor")
        require(current[key] == value, f"{where} {key} 连续性冲突，应为 {current[key]}，收到 {value}")
        track = tracks[key]
        version = track["variants"][value]
        text = track["anchor"] + (" " if english else "") + version.get("hold", version["text"])
        phrases.append(text)
        labels.append([f"入画 · {key} / {value}", text])
    return (" " if english else "").join(phrases)


def performance(beat, where, labels, extra, previs):
    cues = beat.get("craft", {})
    fields(cues, "axis crossing lens action listen subtext turn move", where + ".craft")
    optional(cues, "axis crossing lens action listen subtext turn", where)
    if "move" in cues:
        move = cues["move"]
        fields(move,"start travel stop motive",where+".move")
        values = [words(move.get(k),where+".move."+k) for k in ("start","travel","stop","motive")]
        labels.extend([["运镜动机", values[3]], ["起幅 → 运动 → 落幅", " ".join(values[:3])]])
        require(not beat.get("camera"), where+" move 与 camera 二选一")
        if not previs:
            extra.extend(values[:3])
    for key, title in (("axis", "轴侧"), ("crossing", "过轴依据"), ("lens", "镜头"),
                       ("action", "表演"), ("listen", "听者反应"), ("subtext", "潜台词"), ("turn", "叙事节点")):
        if key in cues:
            labels.append([title, cues[key]])
            if key in ("action", "listen") or (not previs and key in ("lens", "crossing")):
                extra.append(cues[key])


def inspect_episode(plan, clips):
    """跨片匹配同场轴线、同角色声音和显式出入画。"""
    axes, voices = {}, {}
    for c in clips:
        scene = c["clip"].get("scene")
        if scene is not None:
            words(scene, "scene")
        for i, b in enumerate(c["clip"]["beats"], 1):
            where = f"{c['id']} 第{i}拍"
            craft = b.get("craft", {})
            if "axis" in craft:
                require(scene, where + " axis 需 scene")
                axis = craft["axis"]
                if axes.get(scene, axis) != axis:
                    require(craft.get("crossing"), where + " 轴侧改变，缺少 crossing 过轴动作")
                axes[scene] = axis
            if "speaker" in b:
                who = b["speaker"]
                known = voices.setdefault(who, {})
                for key in ("voice", "accent"):
                    if key in b and known.setdefault(key, b[key]) != b[key]:
                        c["warnings"].append(f"{where} {who} 的 {key} 与首个设定不同，复听或核准变体")
        used = {k for b in c["clip"]["beats"] for k in b.get("focus", {})}
        for k in c["design"]["enter"]:
            require("anchor" not in plan["states"][k] or k in used, f"{c['id']} {k} 缺少入画拍 focus")


def breakdown(plan, clips):
    beats, checks, turns = [], [], []
    last = {}
    offset = 0
    for c in clips:
        for i, (b, (start, end)) in enumerate(zip(c["clip"]["beats"], c["times"]), 1):
            row = dict(clip=c["id"], beat=i, start=offset+start, end=offset+end,
                       cut=bool(b.get("cut") or (i == 1 and offset and c["mode"] != "continue")),
                       speaker=b.get("speaker"), offscreen=b.get("offscreen", False),
                       craft=b.get("craft", {}))
            beats.append(row)
            if "turn" in row["craft"]:
                turns.append(dict(time=row["start"], event=row["craft"]["turn"], clip=c["id"]))
            for k, value in b.get("focus", {}).items():
                after = b.get("changes", {}).get(k, value)
                variant = plan["states"][k]["variants"][after]
                checks.append(dict(subject=k, before=value, after=after, previous=last.get(k),
                                   start=row["start"], end=row["end"], clip=c["id"], beat=i,
                                   anchor=plan["states"][k]["anchor"], verify=variant.get("hold", variant["text"]),
                                   status="待对照实片", repair="保留相邻过审镜头，从变化前稳定帧至落稳帧局部修复"))
                last[k] = dict(clip=c["id"], beat=i, end=row["end"])
        offset += c["duration"]
    story = plan.get("production", {}).get("drama")
    alerts = []
    if story is not None:
        fields(story, "setting desire cost change facts seeds knows", "drama")
        for key in ("setting", "desire", "cost", "change"):
            words(story.get(key), key)
        for key in ("facts", "seeds"):
            require(isinstance(story.get(key), list), f"drama.{key} 需数组")
        for fact in story["facts"]:
            fields(fact, "claim jurisdiction source checked", "fact")
            claim = words(fact.get("claim"), "claim")
            optional(fact, "jurisdiction source checked", "fact")
            try:
                source = urlsplit(fact.get("source",""))
                date.fromisoformat(fact.get("checked",""))
                valid = source.scheme == "https" and source.hostname
            except ValueError:
                valid = False
            if not (valid and fact.get("jurisdiction")):
                alerts.append(f"缺法域、来源或日期，暂不依赖该事实：{claim}")
        for seed in story["seeds"]:
            fields(seed,"setup payoff evidence","seed")
            words(seed.get("evidence"), "evidence")
            require(all(type(seed.get(k)) is int for k in ("setup","payoff")) and
                    1 <= seed["setup"] <= seed["payoff"] <= plan["production"]["episodes"],
                    "伏笔回收集早于埋设或超出季长")
        for key, limit in (("hook",3),("conflict",10)):
            if not any(t["time"] < limit and t["event"] == key for t in turns):
                alerts.append(f"前 {limit} 秒未标出 {key}，复核设计意图")
        if not any(.2*offset <= t["time"] < .85*offset and t["event"] in ("reveal","escalation","reversal") for t in turns):
            alerts.append("复核中段是否改变预期")
        if not any(t["time"] >= offset*.75 and t["event"] in ("cliff","payoff") for t in turns):
            alerts.append("复核尾段回收或悬念")
    return dict(information=knowledge(plan,clips), beats=beats, appearances=checks, turns=turns, drama=story, editorial=alerts,
                notes=[dict(clip=c["id"], note=w) for c in clips for w in c["warnings"]])



def knowledge(plan, clips):
    """每拍先检验决定所依赖的信息，再记录新知和遗忘。只使用作者显式声明。"""
    drama = plan.get("production",{}).get("drama", {})
    require(isinstance(drama,dict), "drama 应为对象")
    known, log = {}, []
    roles = {k for k,v in plan.get("assets",{}).items() if v["role"] == "character"} | {"audience"}

    def update(values, kind, clip, index):
        require(isinstance(values,dict), f"{clip} {kind} 需要人物到信息列表的映射")
        for who, events in values.items():
            require(who in roles, f"{clip} 未知知情人 {who}")
            items = known.setdefault(who, set())
            for event in names(events, kind):
                require(kind not in ("uses","forgets") or event in items,
                        f"{clip} 第{index}拍 {who} 尚不知情：{event}")
                if kind == "forgets":
                    items.remove(event)
                else:
                    items.add(event)
                log.append(dict(clip=clip,beat=index,who=who,kind=kind,event=event))

    update(drama.get("knows", {}),"knows","opening",0)
    for c in clips:
        for i,b in enumerate(c["clip"]["beats"],1):
            for kind in ("uses","learns","forgets"):
                update(b.get(kind,{}),kind,c["id"],i)
    return dict(log=log, next_knows={k:sorted(v) for k,v in known.items()})


def rehearsal(clips):
    sound, silent = ["# 听读稿",""], ["# 静音审片稿",""]
    base = 0
    for c in clips:
        for b,(l,r),card in zip(c["clip"]["beats"], c["times"], c["design"]["beats"]):
            stamp = f'{c["id"]} · {base+l:g}–{base+r:g}s'
            silent.extend([f"**{stamp}**  ", " ".join(filter(None,(card["carry"],b["shot"],
                           b.get("camera"),card["prompt"]))), ""])
            if b.get("fx"):
                sound.extend([f'*{stamp} · {b["fx"]}*', ""])
            if "line" in b:
                off = "（画外）" if b.get("offscreen") else ""
                sound.extend([f'**{stamp} · {b["speaker"]}{off}**  ', b["line"], ""])
        base += c["duration"]
    return {"听读.md":"\n".join(sound), "静音.md":"\n".join(silent)}
