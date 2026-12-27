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
    for label, tag in tags.items():
        role = ROLES[plan["assets"][label]["role"]]
        purpose = asset.get("purpose", {}).get(label, "")
        lines.append(f"{role} for {label} from {tag}. {purpose}".rstrip()+anchor(plan["assets"][label]))
    lines.append(asset["draw"]+anchor(asset))
    return assert_english("\n".join(filter(None, lines)).strip(), f"图片 {name}")


def dialogue(beat, voices, tags, locale):
    speaker = beat["speaker"]
    voice = f"with the voice from {tags[voices[speaker]]}" if speaker in voices else ""
    accent = beat.get("accent") or ("" if voice else ACCENTS.get(locale, ""))
    pause = f"allow a {beat['pause']:g}-second pause" if beat.get("pause") else ""
    cues = ", ".join(filter(None, [voice, accent, beat.get("delivery"), pause]))
    off = "Keep all visible mouths closed. Off screen, " if beat.get("offscreen") else ""
    delivery = f" ({cues})" if cues else ""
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
