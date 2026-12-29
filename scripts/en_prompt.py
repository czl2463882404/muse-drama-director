"""英文生成指令。内部元数据和本地文件路径不进入模型请求。"""
import re

from fieldspec import require, words


# 兼容扩展区汉字、全角标点、部首、注音及中日韩兼容区。
_CJK = re.compile(r"[\u2e80-\u33ff\u3400-\u9fff\uf900-\ufaff\ufe10-\ufe1f"
                  r"\ufe30-\ufe6f\uff01-\uffef\U00020000-\U0003fffd]")
ACCENTS = {"en-US": "American English", "en-GB": "British English",
           "en-CA": "Canadian English", "en-AU": "Australian English"}
ROLES = {"character": "Character design", "face": "Facial performance",
         "place": "Physical setting", "prop": "Prop", "style": "Visual style only",
         "frame": "Composition"}


def modern(plan):
    return plan.get("production", {}).get("compiler") == "4.4"


def english(plan):
    language = plan.get("language")
    locale = plan.get("locale", language or "zh")
    if "language" in plan:
        require(language in ("en", "zh"), "language 选 en 或 zh")
    require(re.fullmatch(r"(?:en|zh)(?:-[A-Z]{2})?", words(locale, "locale"), re.ASCII)
            and locale == locale.strip(), "locale 请用 en-US、en-GB、zh-CN 等格式")
    require(not language or locale.split("-")[0] == language, "language 与 locale 冲突")
    return locale.startswith("en")


def assert_english(text, where="模型请求"):
    hit = _CJK.search(text)
    if hit:
        raise ValueError(f"{where} 含中文或全角字符 {hit[0]!r}，请改写英文。译文放 zh，导演备注放 goal/check/post")
    if "\ufffd" in text or any(ord(c) < 32 and c not in "\n\t\r" for c in text):
        raise ValueError(f"{where} 有乱码或控制字符")
    return text


def anchor(asset):
    return (" Preserve these features wherever visible: " + asset["anchors"]) if asset.get("anchors") else ""


def image_request(plan, asset, tags, name):
    ratio = asset.get("ratio", plan["ratio"])
    style = plan.get("style_prompt")
    if plan.get("production",{}).get("style") and asset.get("role") != "frame":
        from art import STYLES
        style = STYLES[plan["production"]["style"]]
    lines = [f"Use the built-in Muse channel and Muse Image 2 to deliver one {ratio} image.",
             "Use only the attached references." if tags else "Create a new image from text.",
             style, plan.get("look")]
    if modern(plan):
        lines = [lines[0], style, plan.get("look")]
        for label, tag in tags.items():
            ref = plan["assets"][label]
            purpose = asset.get("purpose", {}).get(label) or ref.get("desc")
            if label == asset.get("outfit_for"):
                lines.append(prose([f"{tag} for {label}'s face and build only",
                                    ref.get("anchors"), asset.get("purpose", {}).get(label)]))
            else:
                lines.append(reference(ref.get("outfit_for", label), tag, ref, purpose))
        lines.extend([asset["draw"], asset.get("anchors")])
        return assert_english(prose(lines, "\n"), f"图片 {name}")
    for label, tag in tags.items():
        role = ROLES[plan["assets"][label]["role"]]
        purpose = asset.get("purpose", {}).get(label, "")
        lines.append(f"{role} for {label} from {tag}. {purpose}".rstrip()+anchor(plan["assets"][label]))
    lines.append(asset["draw"]+anchor(asset))
    return assert_english("\n".join(filter(None, lines)).strip(), f"图片 {name}")


def dialogue(beat, voices, tags, locale, compact=False):
    speaker = beat["speaker"]
    voice = f"with the voice from {tags[voices[speaker]]}" if speaker in voices else ""
    accent = beat.get("accent") or ("" if voice else ACCENTS.get(locale, ""))
    pause = f"allow a {beat['pause']:g}-second pause" if beat.get("pause") else ""
    cues = ", ".join(filter(None, [voice, accent, beat.get("delivery"), pause]))
    off = "Keep all visible mouths closed. Off screen, " if beat.get("offscreen") else ""
    delivery = f" ({cues})" if cues else ""
    if compact:
        where = " off camera" if beat.get("offscreen") else ""
        return f'{speaker}{where}{delivery}: "{beat["line"]}"'
    return f'{off}{speaker}{delivery} says in English, "{beat["line"]}"'


def render(plan, clip, mode, refs, tags, voices, design, times):
    """按事件顺序写连续段落。准确切点、对白时长留在分镜表。"""
    start = clip.get("start", "")
    heading = {
        "new": "",
        "cut": f"Hard cut to {start.rstrip('.')}. Retain the characters and sound context from the previous video.",
        "continue": "Continue seamlessly from the previous video. Match motion, lighting and ambient sound.",
        "edit": "Edit @Video1, do not continue it.",
        "previs": "Follow the camera, blocking and timing of @Video1.",
        "motion": "Match the subject's movement and rhythm in @Video1.",
    }[mode]
    scene = plan.get("production", {}).get("scene_directions", {}).get(clip.get("scene"))
    lines = [heading, plan.get("style_prompt"), plan.get("look"), scene, start if mode != "cut" else ""]
    remake = plan.get("production", {}).get("remake")
    if remake is not None:
        segments = remake.get("segments") if isinstance(remake, dict) else None
        require(isinstance(segments, list) and all(isinstance(s, dict) for s in segments)
                and [s.get("clip") for s in segments] == [c.get("id") for c in plan["clips"] if isinstance(c, dict)],
                "remake.segments 须按片段顺序逐一绑定 clip")
        segment = next(s for s in segments if s["clip"] == clip["id"])
        require(segment.get("video_ref") is bool(clip.get("source")), f"{clip['id']} 转绘视频附件不符")
        lines.append(words(segment.get("inherit"), f"{clip['id']}.inherit"))
    if modern(plan):
        return direct_video(plan, clip, mode, refs, tags, voices, design, times, lines)
    for name in refs:
        visual = clip.get("wardrobe",{}).get(name,name)
        asset = plan["assets"][visual]
        source = f" from {tags[visual]}" if visual in tags else ""
        lines.append(f"{ROLES[asset['role']]} for {name}{source}. {asset.get('desc', '')}".strip()+anchor(asset))
    lines.extend(design["opening"])
    for i, (beat, card, (left, _)) in enumerate(zip(clip["beats"], design["beats"], times)):
        parts = ["Cut." if beat.get("cut") else ""]
        if "frame" in beat:
            tag = tags[beat["frame"]]
            parts.append(f"Start this shot at {tag}." if not i or beat.get("cut") else
                         f"Reach the pose and framing of {tag} around {left:g} seconds.")
        parts.extend([card["carry"], beat["shot"], beat.get("camera") if mode != "previs" else "",
                      card["prompt"]])
        if beat.get("acting"):
            parts.append(beat["acting"])
        if "line" in beat:
            parts.append(dialogue(beat, voices, tags, plan.get("locale", "en")))
        parts.append(beat.get("fx"))
        lines.append(" ".join(filter(None, parts)))
    if "end_frame" in clip:
        lines.append(f"Finish the movement in the composition of {tags[clip['end_frame']]}.")
    lines.append(clip.get("sound"))
    if clip.get("copy_audio"):
        lines.append(f"Copy the audio from {tags[clip['copy_audio']]} as is.")
    return assert_english("\n".join(filter(None, lines)).strip(), f"视频 {clip['id']}")


def video_request(ratio, duration, mode, files, body):
    parts = [f"Use the built-in Muse channel and Muse Video 2 to deliver one {duration}-second {ratio} video."]
    if mode in ("continue", "cut"):
        parts.append("Attachment 1 is the previous video. Deliver only the new footage.")
    if files:
        parts.append("Use only this request's attachments.")
    return assert_english(" ".join(parts) + "\n" + body)


def prose(parts, sep=" "):
    """只合并同一语境中重复的说明。不同拍、台词、数字和标记不改写。"""
    out = {}
    for part in filter(None, parts):
        part = part.strip()
        if part:
            out.setdefault(part.rstrip(".").casefold(), part if part[-1] in '.!?"' else part + ".")
    return sep.join(out.values())


def reference(name, tag, asset, purpose):
    role = {"character": "identity and wardrobe", "face": "facial detail",
            "prop": "prop detail", "place": "set geometry", "style": "look only",
            "frame": "composition"}[asset["role"]]
    source = f"{tag} for {name} ({role})" if tag else name
    detail = prose([purpose, asset.get("anchors")])
    return f"{source}: {detail}" if detail else source


def camera_for(beat):
    if beat.get("craft",{}).get("move"):
        return ""
    # 只为未指定机位的交互设一个观察点，不替人物增加剧情。
    text = " ".join([beat["shot"], *beat["interaction"].values()])
    if re.search(r"\b(?:camera|shot|close[- ]?up|macro|pan|track|dolly|orbit|wide|insert)\b", text, re.I):
        return ""
    if re.search(r"\b(?:finger|thumb|knuckle|clasp|latch|rim|cuff)\w*\b", text, re.I):
        return "Tight side view, both sides of the contact in the same focal plane"
    return "Steady three-quarter wide, with room for the weight shift and recovery"


def direct_video(plan, clip, mode, refs, tags, voices, design, times, lines):
    if mode == "motion":
        lines[0] = "Use @Video1 for motion timing only. Take appearance and location from the shot references."
    for name in refs:
        visual = clip.get("wardrobe", {}).get(name, name)
        a = plan["assets"][visual]
        lines.append(reference(name, tags.get(visual), a, a.get("desc")))
    lines.extend(design["opening"])
    result = [prose(lines, "\n")]
    beats = clip["beats"]
    timed = any(b.get("cut") for b in beats) or (
        len(beats) > 1 and any("interaction" in b or b.get("fx") for b in beats))
    for i, (b, card, (start, end)) in enumerate(zip(beats, design["beats"], times)):
        parts = ["Cut." if b.get("cut") else ""]
        if b.get("frame"):
            tag = tags[b["frame"]]
            parts.append(f"Open on {tag}" if not i or b.get("cut") else
                         f"Match {tag} at {start:g}s")
        parts.extend([card["carry"], b.get("camera") if mode != "previs" else None, b["shot"]])
        event = b.get("interaction", {})
        parts.extend([event.get("trigger"), event.get("response"), event.get("exit"),
                      card["prompt"], b.get("acting")])
        if "line" in b:
            parts.append(dialogue(b, voices, tags, plan.get("locale", "en-US"), compact=True))
        if b.get("fx") != clip.get("sound"):
            parts.append(b.get("fx"))
        prefix = f"{start:g}-{end:g}s  " if timed else ""
        result.append(prefix + prose(parts))
    if clip.get("end_frame"):
        result.append(f"Land on {tags[clip['end_frame']]}.")
    if clip.get("copy_audio"):
        result.append(f"Copy the audio from {tags[clip['copy_audio']]} as is.")
    elif clip.get("sound"):
        result.append(prose([clip["sound"]]))
    return assert_english("\n".join(filter(None, result)), clip["id"])


def review(clip, warnings):
    """逐镜检查明显矛盾。台词和排除项不参与机位判断。"""
    beats = clip["beats"]
    has_line = any("line" in b for b in beats)
    if clip.get("copy_audio"):
        require(not (has_line or clip.get("sound") or any(b.get("fx") for b in beats)),
                "复制原声与重新指定对白或拟音冲突")
    if has_line:
        require(not re.search(r"\b(no (?:dialogue|speech|voices)|silent throughout)\b",
                              clip.get("sound", ""), re.I), "对白与静音冲突")
    shots = []
    for b in beats:
        if not shots or b.get("cut"):
            shots.append([])
        craft = b.get("craft", {})
        move = craft.get("move", {})
        shots[-1].extend([b.get("camera", ""), b["shot"], b.get("acting",""),
                          craft.get("lens",""), move.get("travel",""),
                          *b.get("interaction", {}).values()])
    for shot in shots:
        raw = " ".join(shot)
        s = re.sub(r"\b(?:avoid|never|without|no|do not)\b[^.!?\n]*", "", raw.lower())
        locked = re.search(r"\b(?:(?:fixed|static) (?:\d+mm |low |high |eye.level |waist.high )*(?:camera|shot|angle|tripod|frame|side|three|overhead|wide|medium|close|profile|insert|two.shot|view)|locked[- ]off|lock the camera|camera (?:stays |is )?locked)\b", s)
        move = re.search(r"\b(?:orbit\w*|whip pan|dutch tilt|dolly (?:in|out|back)|push[- ]in|pushes in|crane shot|camera (?:rolls?|moves?|pans?|circles?)|tracking shot)\b", s)
        require(not (locked and move), "同一镜机位冲突，选择固定或移动，在切点后另设机位")
        require(len(shots)==1 or not re.search(r"\b(?:one continuous (?:take|shot)|unbroken shot)\b",s)
                and not re.search(r"\bno cuts\b",raw,re.I), "分镜切点与一镜到底冲突")
        if re.search(r"shatter|smash",s) and re.search(r"\b(?:kick|shove|punch)\w*",s):
            warnings.append("破碎和二次接触同镜，先看主镜，必要时只补物件或反应")



# 仅进入导演审阅，不给模型发送故障标签、文件路径和历史失败稿。
FIXES = {
    "grip": ("shot interaction camera", "把握手改为非对称接触，标明哪只手想抽回、谁先松开。"),
    "drift": ("refs wardrobe frame shot camera", "缩短遮脸跨度，只用一个身份源，重新核对可见侧。"),
    "slow": ("end shot interaction acting", "从已经承重的姿势起拍，把等待让给落地或下一威胁。"),
    "space": ("shot camera frame start", "重建地标和左右关系，回到轴线同侧。"),
    "prop": ("shot interaction refs frame", "标明持有者、离手方向和最终落点，检查下一镜。"),
    "overlap": ("shot interaction camera", "错开轮廓，缩到一个接触面，切走第二次交互。"),
    "ignored": ("shot camera acting sound interaction refs", "删去次要动作和重复约束，保留唯一的可见变化。"),
    "sound": ("sound fx delivery offscreen", "明确声源和触发点，先试听原声再决定是否补录。"),
}


def compare_take(item, root):
    from fieldspec import fields, load_plan, local_path
    rev = item["clip"]["revision"]
    fields(rev, "manifest issue evidence", "revision")
    words(rev.get("evidence"), "回片时码和现象")
    issue = rev.get("issue")
    require(issue in FIXES, "未知回片问题")
    keys, advice = FIXES[issue]
    old = load_plan(root / local_path(rev.get("manifest"), "上一稿 manifest"))
    prev = next((v for v in old["videos"] if v["id"] == item["id"]), None)
    require(prev, "上一稿缺少同编号镜头")
    def values(clip, key):
        return [clip.get(key), *(b.get(key) for b in clip["beats"])]
    changed = [key for key in keys.split()
               if values(item["clip"], key) != values(prev["clip"], key)]
    def norm(text):
        return re.sub(r"[\W_]+", "", text.casefold())
    require(changed and norm(item["request"]) != norm(prev["request"]),
            "未针对回片修改实际提示词。" + advice)
    item["warnings"].append("待复拍核实：" + rev["evidence"] + " 已调整 " + ", ".join(changed) + "。" + advice)
