"""把导演的场次表编译为 Muse 提示词。纯本地，不调用媒体服务。"""
from __future__ import annotations

import math
import en_prompt
import continuity
import locks
import re
from pathlib import Path

from design import direct, initialize, read_episode
from fieldspec import fields, load_plan, local_path, lookup, names, optional, require, words

SIZES = {"16:9": (1280, 720), "9:16": (720, 1280), "4:3": (960, 720),
         "3:4": (720, 960), "1:1": (720, 720), "21:9": (1680, 720)}
IMAGE_ROLES = {"character", "face", "place", "prop", "style", "frame"}
KIND = {**{key: "Image" for key in IMAGE_ROLES},
        "voice": "Audio", "audio": "Audio", "video": "Video"}
MODES = {"new": "新拍", "continue": "连续续拍", "cut": "硬切续拍",
         "edit": "编辑", "motion": "动作参考", "previs": "三维预演"}
EXTEND = {"continue", "cut"}


def validate_assets(assets):
    require(isinstance(assets, dict), "assets 应为对象，以角色名或素材名为键")
    for name, a in assets.items():
        require(words(name, "素材名") == name, "素材名首尾不能有空格")
        fields(a, "role path desc draw from ratio speech purpose outfit_for anchors", name)
        if "anchors" in a:
            require(a.get("role") in {"prop","place","character","face"}, name+" 非视觉实体")
            en_prompt.assert_english(words(a["anchors"], name+".anchors"),name)
        optional(a, "role path desc draw ratio", name)
        require(a.get("role") in KIND, f"{name}.role 无效")
        if "outfit_for" in a:
            owner=lookup(assets,a["outfit_for"],{"character"},name)
            require(a["role"]=="character" and a.get("from")==[a["outfit_for"]] and
                    "outfit_for" not in owner and a.get("path")!=owner.get("path"), name+" 换装需从独立定妆图派生")
        if "purpose" in a:
            rules = a["purpose"]
            require(isinstance(rules,dict) and "draw" in a and set(rules) <= set(a.get("from", [])),
                    f"{name} purpose 必须指向 from 中的参考")
            for instruction in rules.values():
                words(instruction, name+".purpose")
        if "speech" in a:
            require(a["role"] == "character", f"{name} speech 只适用角色")
            profile = a["speech"]
            fields(profile, "accent wpm voice tone", name)
            optional(profile, "accent voice tone", name)
            if "voice" in profile:
                lookup(assets, profile["voice"], {"voice"}, name)
        if "path" in a:
            local_path(a["path"], name)
        else:
            require(a["role"] in {"character", "place", "prop", "style"} and a.get("desc"),
                    f"{name} 缺 path，纯文本角色、场景、道具或风格须给 desc")
        if "draw" in a or "from" in a or "ratio" in a:
            require(a["role"] in IMAGE_ROLES and "path" in a and "draw" in a,
                    f"{name} 生图素材须为图片并提供 path 和 draw")
            require(a.get("ratio", "16:9") in SIZES, f"{name}.ratio 画幅无效")
            names(a.get("from", []), name + ".from")

    done = set()

    def visit(name, stack):
        if name in done:
            return
        require(name not in stack, f"生图依赖循环：{' → '.join(stack + [name])}")
        for dep in assets[name].get("from", []):
            a = lookup(assets, dep, IMAGE_ROLES, name + ".from")
            require("path" in a, f"{name} 的生图参考「{dep}」需要 path")
            visit(dep, stack + [name])
        done.add(name)

    for name in assets:
        visit(name, [])


def bindings(assets, ordered, root):
    """按实际上传顺序去重，同类附件单独从 1 计数。"""
    counts = dict.fromkeys(KIND.values(), 0)
    result = {}
    seen_paths = {}
    for name in dict.fromkeys(ordered):
        a = assets[name]
        if "path" not in a:
            continue
        path = (root / Path(a["path"]).expanduser()).resolve()
        kind = KIND[a["role"]]
        if path in seen_paths:
            old = seen_paths[path]
            require(result[old]["kind"] == kind, f"同一文件 {path} 被指定为多种媒体")
            result[name] = result[old]
            continue
        counts[kind] += 1
        seen_paths[path] = name
        result[name] = dict(name=name, tag=f"@{kind}{counts[kind]}", kind=kind,
                            path=str(path), index=len(seen_paths))
    files = [v for k, v in result.items() if k == v["name"]]
    require(len(files) <= 10, "超过本机 Super Muse 的 10 个附件上限，精简当前片段素材")
    return {k: v["tag"] for k, v in result.items()}, files


def drawing(plan, name, root):
    a = lookup(plan.get("assets", {}), name, IMAGE_ROLES, "生图")
    require(a.get("draw"), f"{name} 没有 draw 生图要求")
    tags, files = bindings(plan["assets"], a.get("from", []), root)
    if en_prompt.english(plan):
        request = en_prompt.image_request(plan, a, tags, name)
        return dict(prompt=request, request=request, directed_image=True, files=files,
                    ratio=a.get("ratio", plan["ratio"]), path=str((root / Path(a["path"]).expanduser()).resolve()))
    prompt = [plan.get("style_prompt"), plan.get("look", "")]
    for label, tag in tags.items():
        prompt.append(f"{label}参考 {tag}。")
    prompt.append(a["draw"])
    return dict(prompt="\n".join(filter(None, prompt)), files=files,
                ratio=a.get("ratio", plan["ratio"]), path=str((root / Path(a["path"]).expanduser()).resolve()))


def describe(name, a, tag):
    label = {"character": "人物造型", "face": "面部表演参考", "place": "实际拍摄场景",
             "prop": "道具", "style": "仅参考画风"}[a["role"]]
    ref = f"取自 {tag}" if tag else ""
    return f"{label}「{name}」{ref}。{a.get('desc', '')}"


def compile_clip(plan, clip, root, current=None):
    assets = plan.get("assets", {})
    english = en_prompt.english(plan)
    fields(clip, "id goal mode refs source start beats end_frame sound copy_audio check stage track expect scene casebook wardrobe wardrobe_change match join revision", "片段")
    require(clip.get("join","auto") in ("auto","action","reverse","jump"),"join 可选 auto/action/reverse/jump")
    cid = words(clip.get("id"), "片段 id")
    require(cid == clip["id"] and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,55}", cid)
            and not re.fullmatch(r"(?i)CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", cid),
            f"片段 id 无效：{cid}，请用 C01 等短编号")
    optional(clip, "mode goal source start end_frame sound copy_audio check scene", cid)
    mode = clip.get("mode", "new")
    require(mode in MODES, f"{cid} 模式无效")
    source = clip.get("source")
    require(bool(source) == (mode != "new"), f"{cid} 仅 new 省略 source，其他模式均需一条来源视频")
    if source:
        lookup(assets, source, {"video"}, cid)
    if mode == "cut":
        require(clip.get("start"), f"{cid} 硬切续拍需用 start 说明切到哪里")
    refs = names(clip.get("refs", []), f"{cid}.refs")
    for name in refs:
        lookup(assets, name, IMAGE_ROLES - {"frame"}, f"{cid}.refs")
    if any(k in clip for k in ("wardrobe","wardrobe_change","match")):
        require(english,cid+" 换装和实帧接入需英语项目")
    require(not any("outfit_for" in assets[n] for n in refs),cid+" 换装需用 wardrobe，refs 保留原角色")
    beats = clip.get("beats")
    require(isinstance(beats, list) and beats, f"{cid} 需要非空 beats 数组")
    if english:
        beats = [dict(b) if isinstance(b, dict) else b for b in beats]
        clip = dict(clip, beats=beats)
    others = []
    warnings = []
    times = []
    voices = {}
    lines = set()
    start = shot_start = 0
    for i, beat in enumerate(beats):
        loc = f"{cid} 第{i+1}拍"
        fields(beat, "end shot camera opening_camera cut frame speaker line delivery voice offscreen fx vfx light depth changes post "
                     "zh pause wpm accent focus craft uses learns forgets preserves cue_ids line_reason show_parts still visible_refs acting hold_reason interaction", loc)
        optional(beat,"acting hold_reason opening_camera",loc)
        words(beat.get("shot"), loc + ".shot")
        if "interaction" in beat:
            require(en_prompt.modern(plan), "interaction 需要 production.compiler 4.4")
            event = beat["interaction"]
            fields(event, "trigger response exit", loc)
            for key in ("trigger", "response"):
                words(event.get(key), loc+"."+key)
            optional(event, "exit", loc)
            if not beat.get("camera") and mode != "previs" and (not i or beat.get("cut")):
                inferred = en_prompt.camera_for(beat)
                if inferred:
                    beat["camera"] = inferred
        if "acting" in beat:
            require(english, "acting 仅用于英文工程")
            en_prompt.assert_english(beat["acting"],loc)
        require(english or "show_parts" not in beat,loc+" show_parts 需要英语工程")
        optional(beat, "camera frame speaker line delivery voice fx zh accent", loc)
        if {"zh", "pause", "wpm", "accent"}.intersection(beat):
            require(english and "line" in beat, f"{loc} zh/pause/wpm/accent 需绑定英文 line")
        end = beat.get("end")
        require(type(end) in (int, float) and start < end <= 30 and math.isfinite(end),
                f"{loc} end 须递增且不超过 30 秒")
        require(type(beat.get("cut", False)) is bool, f"{loc}.cut 要用 true 或 false")
        require(type(beat.get("offscreen", False)) is bool, f"{loc}.offscreen 要用 true 或 false")
        require(i or not beat.get("cut"), f"{loc} 开头切换用片段模式 cut")
        if beat.get("cut"):
            if mode == "previs" and start - shot_start < 3:
                warnings.append(f"{shot_start:g} 秒开始的预演镜头不足 3 秒，可能漏切")
            shot_start = start
        if "frame" in beat:
            lookup(assets, beat["frame"], {"frame"}, loc)
            require(i or mode != "continue", f"{loc} 无缝续拍由原视频衔接，勿另设首帧")
            others.append(beat["frame"])
        if "line" in beat:
            words(beat.get("speaker"), loc + ".speaker")
            speaker = beat["speaker"]
            require(speaker in refs, f"{loc} 说话人「{speaker}」需放进 refs，可用纯文本角色")
            lookup(assets, speaker, {"character"}, loc)
            if english:
                profile = assets[speaker].get("speech", {})
                for key in ("accent", "voice", "wpm"):
                    if key in profile:
                        beat.setdefault(key, profile[key])
                if "tone" in profile and not beat.get("voice"):
                    beat["delivery"] = ", ".join(filter(None, [profile["tone"], beat.get("delivery")]))
            if "voice" in beat:
                voice = beat["voice"]
                lookup(assets, voice, {"voice"}, loc)
                require(voices.setdefault(speaker, voice) == voice, f"{loc} 同一人绑定了不同声线")
                others.append(voice)
            if beat["line"] in lines:
                warnings.append(f"{loc} 台词重复，检查是否为有意复述")
            lines.add(beat["line"])
        else:
            require(not {"voice", "speaker", "delivery", "offscreen"}.intersection(beat), f"{loc} 声线和说话人需绑定 line")
        times.append((start, end))
        start = end
    require(start >= 4 and float(start).is_integer(), f"{cid} 最后一拍的 end 要是 4–30 的整数秒")
    duration = int(start)
    if "end_frame" in clip:
        lookup(assets, clip["end_frame"], {"frame"}, cid)
        others.append(clip["end_frame"])
    copy = clip.get("copy_audio")
    if copy:
        require(mode not in EXTEND, f"{cid} 续拍不支持精确复制音轨，可后期合入原声")
        lookup(assets, copy, {"audio", "video"}, cid)
        require(assets[copy]["role"] != "video" or source == copy, f"{cid} 视频原声应来自 source")
        require(not voices, f"{cid} 原声复制与另配音色含义冲突，请选一种")
        others.append(copy)
    if duration > 20:
        warnings.append("超过 20 秒，检查漏镜与顺序，密集事件可拆为约 10 秒一段")
    expanded = list(refs)
    design = direct(plan, clip, expanded, initialize(plan) if current is None else current, times, warnings, english)
    refs = expanded
    ordered = ([source] if source else []) + refs + others
    if english:
        locks.prepare(plan,clip,design,ordered)
    narrative = [*design["opening"], *(c["carry"] + c["prompt"] for c in design["beats"]),
                 plan.get("style_prompt", ""), plan.get("look", ""), clip.get("start", ""), clip.get("sound", "")]
    narrative.extend(assets[name].get("desc", "") for name in refs)
    for beat in beats:
        narrative.extend(beat.get(k, "") for k in ("shot", "fx", "delivery", "acting"))
        if mode != "previs":
            narrative.append(beat.get("camera", ""))
    for line in sorted(lines):
        quoted = re.compile(r'''[「『“‘"']\s*''' + re.escape(line.strip()) + r'''\s*[」』”’"']''')
        if any(quoted.search(s) for s in narrative):
            warnings.append(f"台词「{line}」也写在画面或声音说明里，请确认只在 line 保留原话")
    if mode == "previs":
        if duration > 10:
            warnings.append("预演超过 10 秒，后段容易漂移，建议在切点拆分")
        if duration - shot_start < 3:
            warnings.append(f"{shot_start:g} 秒开始的预演镜头不足 3 秒，可能漏切")
    if len(voices) > 1:
        warnings.append("检查是否串声，声线相近时可按说话人拆段")
    elif voices and len({b["speaker"] for b in beats if "line" in b}) > 1:
        warnings.append("多名角色共用一段，只有部分人指定了声样。复核画外音与口型归属，串声时优先分轨补音")
    if lines and re.search(r"no speech|无对白|无人声|无人说话|全程静音", clip.get("sound",""), re.I):
        warnings.append("本段含台词，与声场中的静音或无对白要求可能冲突")
    if any(b.get("cut") for b in beats) and re.search(
            r"一镜到底|全程不切|no cuts|one continuous shot", " ".join(narrative), re.I):
        warnings.append("指定一镜到底的同时出现切镜，请确认分镜点")
    if any(re.search(r"(?:8K|4K|1080p|60\s*fps|2160p)", note, re.I) for note in narrative):
        warnings.append("核对高分辨率或高帧率要求，官方 API 原片为 720p、24 fps，另行处理交付规格")
    if mode in EXTEND and not any(assets[n]["role"] == "character" and "path" in assets[n] for n in refs):
        warnings.append("续拍若有固定人物，请重复附上同版角色图")

    tags, files = bindings(assets, ordered, root)
    if english:
        from case_direction import direct as direct_cases
        locks.apply(plan,clip,design,tags)
        direct_cases(plan,clip,design,times)
        body = en_prompt.render(plan, clip, mode, refs, tags, voices, design, times)
        if en_prompt.modern(plan):
            en_prompt.review(clip, warnings)
        request = en_prompt.video_request(plan["ratio"], duration, mode, files, body)
    else:
        body, request = chinese_prompt(plan, clip, mode, refs, tags, voices, design, times, duration, files)
    if re.search(r"@图片\d+|<Subject\s*\d+>|(?<![\w])图\d+(?=\s|中|为|[的、，。])|Ref2VA|Seedance", body, re.I):
        warnings.append("正文里含其他工具的素材标记或模型名，请移除并用本计划的素材名引用")
    item = dict(id=cid, mode=mode, duration=duration, ratio=plan["ratio"], files=files,
                times=times, prompt=body, request=request, warnings=warnings, clip=clip, design=design)
    if "revision" in clip:
        require(en_prompt.modern(plan), "回片修订需使用 4.4 编译器")
        en_prompt.compare_take(item, root)
    if english:
        item["locale"] = plan.get("locale", "en")
    return item


def chinese_prompt(plan, clip, mode, refs, tags, voices, design, times, duration, files):
    assets, beats, copy = plan.get("assets", {}), clip["beats"], clip.get("copy_audio")
    heading = {
        "new": "",
        "cut": "Hard cut to " + clip.get("start", "").rstrip("。") + "。延续上一段视频中相关人物和声音的上下文。",
        "continue": "Continue seamlessly from the previous video. 延续动作方向、光线与环境声。",
        "edit": "Edit @Video1, do not continue it.",
        "previs": "按 @Video1 的机位、站位和节奏拍摄。",
        "motion": "采用 @Video1 的主体动作与节奏。",
    }[mode]
    prompt = [heading, plan.get("style_prompt"), plan.get("look", "")]
    if mode != "cut" and clip.get("start"):
        prompt.append(clip["start"])
    prompt.extend(describe(n, assets[n], tags.get(n)) for n in refs)
    prompt.extend(design["opening"])
    for i, (b, (left, right)) in enumerate(zip(beats, times)):
        pieces = [f"{left:g}–{right:g} 秒"]
        if b.get("cut"):
            pieces.append("切镜。")
        if b.get("frame"):
            tag = tags[b["frame"]]
            pieces.append(f"本镜从 {tag} 开始。" if not i or b.get("cut") else f"约在此时达到 {tag} 的状态。")
        if design["beats"][i]["carry"]:
            pieces.append(design["beats"][i]["carry"])
        pieces.append(b["shot"])
        if mode != "previs" and b.get("camera"):
            pieces.append(b["camera"])
        if design["beats"][i]["prompt"]:
            pieces.append(design["beats"][i]["prompt"])
        if "line" in b:
            speaker = b["speaker"]
            voice = f"用 {tags[voices[speaker]]} 的声音" if speaker in voices else ""
            who = f"画面中的人闭口。{speaker}的画外音" if b.get("offscreen") else speaker
            pieces.append(f"{who}{voice}{b.get('delivery', '')}说「{b['line']}」")
        if "fx" in b:
            pieces.append(b["fx"])
        prompt.append(" ".join(pieces))
    if "end_frame" in clip:
        prompt.append(f"动作落在 {tags[clip['end_frame']]} 所示的结束画面。")
    if "sound" in clip:
        prompt.append(clip["sound"])
    if copy:
        prompt.append(f"Copy the audio from {tags[copy]} as is.")
    body = "\n".join(filter(None, prompt))
    previous = "第 1 个附件是要续拍的上一段视频，只交付新拍的部分。" if mode in EXTEND else ""
    header = (f"请通过 Muse 内置通道用 Muse Video 2 生成并交付一条 {plan['ratio']}、{duration} 秒的视频。"
              f"{previous}使用本次附件和以下视频提示词。\n")
    if not files:
        header = header.replace("本次附件和", "")
    return body, header + body


def compile_plan(plan, root):
    fields(plan, "title ratio look assets clips states opening effects production style_prompt language locale", "项目")
    require(isinstance(plan.get("production", {}), dict), "production 需要 JSON 对象")
    if "style" in plan.get("production", {}):
        from art import resolve
        resolve(plan)
    production = plan.get("production", {})
    if "compiler" in production:
        require(production["compiler"] == "4.4", "未知提示词编译器")
        plan.setdefault("locale", "en-US")
        require(en_prompt.english(plan), "4.4 使用英文请求，中文旧工程沿用原编译器")
        plan.setdefault("ratio", "9:16")
        production.setdefault("storyboards", "auto")
        production.setdefault("casebook", "suggest")
    vertical = production.get("route") in ("A","B") and str(production.get("platform", "")).lower() == "tiktok"
    plan.setdefault("ratio", "9:16" if vertical else "16:9")
    words(plan.get("title"), "title")
    optional(plan, "look ratio style_prompt", "项目")
    require(plan.get("ratio") in SIZES, "ratio 选择 " + "、".join(SIZES))
    validate_assets(plan.get("assets", {}))
    if en_prompt.english(plan):
        for name, asset in plan.get("assets", {}).items():
            if asset.get("draw"):
                drawing(plan, name, root)
    require(isinstance(plan.get("clips"), list) and plan["clips"], "clips 须是非空数组")
    directions = production.get("scene_directions", {})
    require(isinstance(directions, dict), "scene_directions 应为场景到英文调度说明的映射")
    for scene, value in directions.items():
        words(scene, "scene")
        en_prompt.assert_english(words(value, scene), scene)
    results = {}
    current = initialize(plan)
    locks.validate(plan)
    if "storyboards" in production:
        import cinema
        cinema.expand(plan,root,current)
        validate_assets(plan.get("assets",{}))
        if production["storyboards"]=="auto":
            for name,asset in plan["assets"].items():
                if asset.get("role")=="frame" and asset.get("draw"):
                    drawing(plan,name,root)
    if any("parts" in v for v in plan.get("states",{}).values()):
        require(en_prompt.english(plan),"parts 需要英文工程")
    for clip in plan["clips"]:
        if clip.get("join")=="action":
            require(en_prompt.english(plan),"连续动作接片需要英文工程")
            prev = list(results.values())[-1]["clip"] if results else {}
            require(clip.get("beats") and isinstance(clip["beats"][0],dict),"连续动作需要起始拍")
            require("frame" not in clip["beats"][0] or clip.get("match") or
                    clip["beats"][0]["frame"]==prev.get("end_frame"), "连续动作与手工独立首帧冲突")
            require(prev.get("scene") and prev["scene"]==clip.get("scene") and
                    not clip.get("wardrobe_change") and clip.get("mode","new")=="new",
                    "连续动作需同场同装且为独立新拍")
        item = compile_clip(plan, clip, root, current)
        current = item["design"]["closing"]
        require(item["id"].lower() not in results, f"片段编号重复：{item['id']}")
        results[item["id"].lower()] = item
    clips = list(results.values())
    if en_prompt.english(plan):
        from rehearsal35 import validate
        validate(plan, clips)
    locks.inspect(clips)
    if any("match" in c["clip"] for c in clips):
        from take34 import check_links
        check_links(clips,root)
    continuity.inspect_episode(plan, clips)
    continuity.knowledge(plan, clips)
    remake=production.get("remake",{})
    require(isinstance(remake,dict),"remake 需要对象")
    if "policy" in remake or "record_hash" in remake or any(
        set(b).intersection(("preserves","cue_ids","line_reason")) for c in clips for b in c["clip"]["beats"]):
        from adaptation import check
        check(plan,clips,root)
    return clips
