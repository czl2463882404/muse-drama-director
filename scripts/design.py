"""视觉设定、走位和有状态的分镜。保留导演备注与视频正文的边界。"""
from __future__ import annotations

import re
import continuity

from fieldspec import fields, load_plan, local_path, lookup, names, optional, require, words


def read_episode(path):
    plan = _read_episode(path)
    if isinstance(plan, dict):
        production = plan.get("production", {})
        require(isinstance(production, dict), "production 需要 JSON 对象")
        if "style" in production:
            from art import resolve
            resolve(plan)
    return plan


def _read_episode(path):
    """共享资产路径相对其定义文件，避免不同集的同名文件互相污染。"""
    from casting import expand
    plan = load_plan(path)
    if isinstance(plan,dict):
        production = plan.get("production", {})
        if isinstance(production,dict) and isinstance(production.get("remake"),dict) and production["remake"].get("policy")=="one-to-one":
            from adaptation import inside
            for key in ("bible","inherit"):
                if key in plan:
                    inside(path.parent,plan[key])
        expand(plan)
    if isinstance(plan, dict) and "inherit" in plan:
        handoff = path.resolve().parent / local_path(plan.pop("inherit"), "inherit")
        incoming = load_plan(handoff)
        fields(incoming, "opening", "交接文件")
        require(isinstance(incoming.get("opening"), dict) and isinstance(plan.get("opening", {}), dict),
                "交接文件和本集 opening 须为状态映射")
        plan["opening"] = {**incoming["opening"], **plan.get("opening", {})}
    if not isinstance(plan, dict) or "bible" not in plan:
        return plan
    file = (path.resolve().parent / local_path(plan.pop("bible"), "bible")).resolve()
    shared = load_plan(file)
    if isinstance(shared,dict):
        expand(shared)
    fields(shared, "ratio look assets states effects language locale style_prompt", "共享设定")
    for key in ("ratio", "look", "language", "locale", "style_prompt"):
        if key in shared:
            plan.setdefault(key, shared[key])
    for key in ("assets", "states", "effects"):
        inherited = shared.get(key, {})
        current = plan.get(key, {})
        require(isinstance(inherited, dict) and isinstance(current, dict), f"{key} 应为对象")
        clashes = inherited.keys() & current.keys()
        require(not clashes, f"共享与单集 {key} 重名：{', '.join(sorted(clashes))}，新版本请另取名")
        if key == "assets":
            for label, asset in inherited.items():
                if isinstance(asset, dict) and "path" in asset:
                    asset["path"] = str((file.parent / local_path(asset["path"], label)).resolve())
        if current or inherited:
            plan[key] = {**inherited, **current}
    return plan


def state_map(values, tracks, where):
    require(isinstance(values, dict), f"{where} 需要状态名到版本名的映射")
    for key, v in values.items():
        require(key in tracks, f"{where} 未定义状态对象「{key}」")
        words(v, where)
        require(v in tracks[key]["variants"], f"{where}「{key}」没有「{v}」版本")
    return values


def initialize(plan):
    assets = plan.get("assets", {})
    effects = plan.get("effects", {})
    tracks = plan.get("states", {})
    require(isinstance(tracks, dict) and isinstance(effects, dict), "states 与 effects 应为对象")
    for name, effect in effects.items():
        words(name, "招式或特效名")
        fields(effect, "shape texture scale layer", name)
        words(effect.get("shape"), name + ".shape")
        optional(effect, "texture scale layer", name)
        require(effect.get("layer", "muse") in {"muse", "post"}, f"{name}.layer 选 muse 或 post")
    initial = {}
    for key, track in tracks.items():
        words(key, "跟踪对象")
        fields(track, "initial variants anchor transitions assets parts", key)
        variants = track.get("variants")
        require(isinstance(variants, dict) and variants, f"{key} 缺少 variants")
        for label, version in variants.items():
            words(label, f"{key} 版本")
            fields(version, "text ref hold mute positions", f"{key}/{label}")
            words(version.get("text"), f"{key}/{label}.text")
            optional(version, "hold", f"{key}/{label}")
            for who in names(version.get("mute", []), f"{key}/{label}.mute"):
                lookup(assets, who, {"character"}, key)
            if "ref" in version:
                lookup(assets, version["ref"], {"prop", "character", "place", "style", "face"}, key)
        continuity.validate_track(key, track)
        if "assets" in track:
            require("anchor" in track, f"{key} 绑定资产需 anchor")
            for item in names(track["assets"],key+".assets"):
                lookup(assets,item,{"prop","character","place","face"},key)
        initial[key] = track.get("initial")
    state_map(initial, tracks, "initial")
    initial.update(state_map(plan.get("opening", {}), tracks, "本集 opening"))
    return initial


def position(x, y):
    return ("左侧" if x < 35 else "右侧" if x > 65 else "中央") + (
        "前景" if y > 65 else "远景" if y < 35 else "中景")


def block(stage, refs, assets, loc, notes, english=False):
    require(isinstance(stage, dict), f"{loc}.stage 需要以人名为键的对象")
    output = []
    points = []
    for who, mark in stage.items():
        require(who in refs, f"{loc} 站位人物「{who}」不在本段 refs")
        lookup(assets, who, {"character"}, loc)
        fields(mark, "at landmark facing pose", who)
        for key in ("landmark", "facing"):
            words(mark.get(key), f"{who}.{key}")
        optional(mark, "pose", who)
        pair = mark.get("at")
        require(isinstance(pair, list) and len(pair) == 2
                and all(type(v) in (int, float) and 0 <= v <= 100 for v in pair),
                f"{loc} {who}.at 坐标需要两个 0–100 数字，依次为横向和纵深")
        x, y = pair
        for prev, px, py in points:
            if abs(px-x) < 7 and abs(py-y) < 7:
                notes.append(f"{loc} 开场 {prev} 和 {who} 的站位接近，检查遮挡是否有意")
        points.append((who, x, y))
        if english:
            side = "left" if x < 35 else "right" if x > 65 else "center"
            depth = "foreground" if y > 65 else "background" if y < 35 else "middle ground"
            pose = ", " + mark["pose"] if mark.get("pose") else ""
            output.append(f"{who} is in the {side} {depth} at {mark['landmark']}, facing {mark['facing']}{pose}.")
        else:
            pose = "，" + mark["pose"] if mark.get("pose") else ""
            output.append(f"{who}在画面{position(x,y)}的{mark['landmark']}，面朝{mark['facing']}{pose}。")
    return output


def sentence(s, english=False):
    return s if s.endswith(("。", "！", "？", "…", ".", "!", "?")) else s + ("." if english else "。")


def light_text(light, loc, english=False):
    fields(light, "source response", loc + ".light")
    source = words(light.get("source"), loc + ".light.source")
    surface = words(light.get("response"), loc + ".light.response")
    return sentence(source, english) + (" " if english else "") + sentence(surface, english)


def ability(card, registry, shown, loc, english=False):
    fields(card, "effect phase motion reaction", loc + ".vfx")
    name = words(card.get("effect"), loc + ".vfx.effect")
    require(name in registry, f"{loc} 未登记特效「{name}」")
    entry = registry[name]
    optional(card, "phase reaction", loc)
    motion = words(card.get("motion"), loc + ".vfx.motion")
    parts = []
    if name not in shown:
        parts.extend(sentence(entry[key], english) for key in ("shape", "texture", "scale") if key in entry)
        shown.add(name)
    parts.append(sentence(motion, english))
    if card.get("reaction"):
        parts.append(sentence(card["reaction"], english))
    return name, entry.get("layer", "muse"), (" " if english else "").join(parts)


def reading_time(text):
    han = len(re.findall(r"[\u3400-\u9fff\u3040-\u30ff]", text))
    chunks = len(re.findall(r"[a-zA-Z0-9]+(?:'[a-zA-Z]+)?", text))
    return round(han / 4.8 + chunks / 2.6, 2)


def direct(plan, clip, refs, current, times, notes, english=False):
    """从前一段的离场状态推导本段。返回新副本，失败不会修改源计划。"""
    assets = plan.get("assets", {})
    separator = " " if english else ""
    tracks = plan.get("states", {})
    loc = clip["id"]
    expected = state_map(clip.get("expect", {}), tracks, loc + ".expect")
    for k, val in expected.items():
        require(current[k] == val, f"{loc} 连续性冲突：{k} 已是「{current[k]}」，开场却要求「{val}」")
    visible = names(clip.get("track", []), loc + ".track")
    for key, track in tracks.items():
        if set(track.get("assets", [])) & set(refs):
            require(key in visible, f"{loc} 绑定资产未跟踪，需 track {key}")
    before, changes, cards = {}, [], []
    opening = []
    next_state = current.copy()
    for obj in visible:
        require(obj in tracks, f"{loc} 未定义跟踪对象「{obj}」")
        label = current[obj]
        before[obj] = label
        version = tracks[obj]["variants"][label]
        if "anchor" not in tracks[obj]:
            opening.append(sentence(version.get("hold", version["text"]), english))
        selection = version.get("ref")
        other = {v["ref"] for v in tracks[obj]["variants"].values() if "ref" in v} - {selection}
        require(not other.intersection(refs), f"{loc} {obj} 的参考图与当前版本「{label}」冲突")
        if selection and selection not in refs:
            refs.append(selection)
    staging = block(clip.get("stage", {}), refs, assets, loc, notes, english)
    uses_previs = clip.get("mode") == "previs"
    if not uses_previs:
        opening += staging
    seen = set()
    pending = {}
    for i, (beat, (left, right)) in enumerate(zip(clip["beats"], times)):
        where = f"{loc} 第{i+1}拍"
        if "speaker" in beat:
            for key, value in next_state.items():
                muted = tracks[key]["variants"][value].get("mute", [])
                require(beat["speaker"] not in muted,
                        f"{where} {beat['speaker']} 在 {key}/{value} 已失声，核对时间或录音来源")
        extra = []
        labels = []
        carry_in = ""
        if beat.get("cut") and pending:
            carry_in = separator.join(sentence(v, english) for v in pending.values())
            labels.append(["接上镜", carry_in])
            pending.clear()
        repeated = continuity.focus(beat, visible, tracks, next_state, where, labels, english)
        carry_in = separator.join(filter(None, (carry_in, repeated)))
        continuity.performance(beat, where, labels, extra, uses_previs)
        if "depth" in beat:
            words(beat["depth"], where + ".depth")
            labels.append(["纵深", beat["depth"]])
            if not uses_previs:
                extra.append(sentence(beat["depth"], english))
        if "vfx" in beat:
            card = beat["vfx"]
            name, layer, description = ability(card, plan.get("effects", {}), seen, where, english)
            heading = "后期" if layer == "post" else "招式"
            labels.append([" · ".join(filter(None, (heading, name, card.get("phase")))), description])
            if layer == "muse":
                extra.append(description)
            if card.get("phase") in {"命中", "爆发", "破坏", "impact", "burst", "destruction"}:
                if not card.get("reaction") and not beat.get("changes"):
                    notes.append(f"{where} {name} 要看清落点，检查对手、地形或道具受到什么影响")
                if not beat.get("light") and layer == "muse":
                    notes.append(f"{where} 若 {name} 发光，补写近处材质的明暗变化")
        if "light" in beat:
            value = light_text(beat["light"], where, english)
            labels.append(["用光", value])
            extra.append(value)
        delta = state_map(beat.get("changes", {}), tracks, where + ".changes")
        for obj, end in delta.items():
            require(obj in visible, f"{where}「{obj}」改变前要放入该段 track")
            old = next_state[obj]
            require(end != old, f"{where} {obj} 已是「{old}」，请检查是否重复了动作")
            next_state[obj] = end
            version = tracks[obj]["variants"][end]
            value = sentence(version["text"], english)
            if "anchor" in tracks[obj]:
                require(obj in beat.get("focus", {}), f"{where} {obj} 变化前需 focus")
                require(end in tracks[obj]["transitions"][old], f"{where} {obj} 禁止 {old} → {end}")
            else:
                pending[obj] = version.get("hold", value)
            extra.append(value)
            labels.append([f"{obj} · {old} → {end}", value])
            changes.append(dict(beat=i+1, time=right, subject=obj, before=old, after=end))
        if beat.get("line"):
            if english:
                from speech import estimate as speech_estimate
                estimate = speech_estimate(beat)["seconds"]
            else:
                estimate = reading_time(beat["line"])
            if estimate > right-left + (1e-6 if english else .25):
                notes.append(f"{where} 台词粗估需 {estimate:g} 秒，本拍 {right-left:g} 秒，请试读并留气口")
        if "post" in beat:
            labels.append(["剪辑", words(beat["post"], where + ".post")])
        cards.append(dict(labels=labels, prompt=separator.join(extra), carry=carry_in))
    return dict(enter=before, leave={k: next_state[k] for k in visible}, changes=changes,
                opening=opening, staging=staging, beats=cards, closing=next_state)
