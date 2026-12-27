"""英语排练、双语对白、字幕和本地 Whisper 词级回核。"""
import argparse
import difflib
import json
import math
import re
import textwrap
from pathlib import Path
from fieldspec import load_plan, require

WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")


def tokens(text):
    return WORD.findall(text.lower().replace("’", "'"))


def estimate(beat):
    rate, pause = beat.get("wpm", 145), beat.get("pause", 0)
    for val in (rate, pause):
        require(type(val) in (int, float) and math.isfinite(val), "语速和停顿应为有限数")
    require(60 <= rate <= 260 and 0 <= pause <= 30, "语速或停顿超范围")
    count = len(tokens(beat["line"]))
    require(count, "对白没有可读词")
    return dict(words=count, seconds=round(60 * count / rate + pause, 3), wpm=rate, pause=pause)


def dialogue(clips):
    offset = 0
    for clip in clips:
        for beat, (a, b) in zip(clip["clip"]["beats"], clip["times"]):
            if "line" not in beat:
                continue
            stats = estimate(beat)
            yield dict(clip=clip["id"], start=a+offset, end=b+offset,
                       speaker=beat["speaker"], line=beat["line"], zh=beat.get("zh", ""),
                       offscreen=beat.get("offscreen", False), accent=beat.get("accent", ""),
                       overflow=stats["seconds"] > b-a+1e-6, **stats)
        offset += clip["duration"]


def ass_time(sec):
    cs = round(sec*100)
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"


def captions(rows, vertical):
    from ledger import timecode
    w, h, size, limit = (1080, 1920, 54, 28) if vertical else (1920, 1080, 58, 48)
    left, right, bottom = (90, 200, 510) if vertical else (160, 160, 105)
    ass = [f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,Arial,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H66000000,-1,0,0,0,100,100,0,0,1,3,1,2,{left},{right},{bottom},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""]
    srt, checks = [], []
    for r in rows:
        require(not re.search(r"[{}\\<>]", r["line"]), "对白中含字幕控制字符")
        lines = textwrap.wrap(" ".join(r["line"].split()), limit, break_long_words=False)
        groups = [lines[i:i+2] for i in range(0, len(lines), 2)]
        duration = (r["end"]-r["start"])/len(groups)
        require(duration >= .01, "字幕时段不足")
        for i, part in enumerate(groups):
            a = r["start"] + i*duration
            b = a+duration
            line = "\n".join(part)
            srt.append(f"{len(srt)+1}\n{timecode(a)} --> {timecode(b)}\n{line}\n")
            ass.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Main,,0,0,0,,"+line.replace("\n", r"\N"))
            checks.append(dict(clip=r["clip"], start=a, end=b, cps=round(len(line)/duration, 2),
                               review=len(line)/duration > 20 or max(map(len,part)) > limit))
    return "\n".join(srt), "\n".join(ass)+"\n", dict(canvas=[w,h], margins=[left,right,bottom], cues=checks)


def compare(rows, data):
    """对齐整集字词，避免把整体时移误判成漏词。"""
    actual = data.get("words")
    if actual is None:
        actual = [w for s in data["segments"] for w in s["words"]]
    observed, meta, expected, spans = [], [], [], []
    last = 0
    for w in actual:
        require(last <= w["start"] <= w["end"] and math.isfinite(w["end"]), "ASR 时间戳无效")
        last = w["start"]
        for tok in tokens(w["word"]):
            observed.append(tok)
            meta.append(w)
    for r in rows:
        begin = len(expected)
        expected.extend(tokens(r["line"]))
        spans.append((begin, len(expected)))
    matcher = difflib.SequenceMatcher(None, expected, observed, autojunk=False)
    matches, errors = {}, []
    for op, a, b, c, d in matcher.get_opcodes():
        if op == "equal":
            matches.update(zip(range(a,b), range(c,d)))
        else:
            errors.append(dict(op=op, expected=expected[a:b], heard=observed[c:d],
                               word_index=a, start=meta[c]["start"] if c < len(meta) else None))
    result = []
    for r, (a,b) in zip(rows, spans):
        found = [meta[matches[i]] for i in range(a,b) if i in matches]
        speakers = sorted({w["speaker"] for w in found if w.get("speaker")})
        partial = len(found) != b-a or any(not w.get("speaker") for w in found)
        start, end = (found[0]["start"], found[-1]["end"]) if found else (None,None)
        result.append(dict(clip=r["clip"], speaker=r["speaker"], detected=speakers,
                           start=start, end=end, missing=b-a-len(found),
                           timing_review=not found or start < r["start"]-.25 or end > r["end"]+.25,
                           speaker_review=(True if any(s != r["speaker"] for s in speakers)
                                           else None if partial else False),
                           duration_error=round(end-start-r["seconds"],3) if len(found)==b-a and found else None))
    return dict(differences=errors, lines=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dialogue", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--asr", type=Path)
    source.add_argument("--media", type=Path)
    parser.add_argument("--weights", type=Path)
    args = parser.parse_args()
    if args.media:
        require(args.weights and args.weights.is_file(), "指定已安装的可信本地 Whisper .pt 权重")
        import whisper
        model = whisper.load_model(str(args.weights.resolve()), device="cpu")
        data = model.transcribe(str(args.media.resolve()), language="en", word_timestamps=True, fp16=False)
    else:
        data = load_plan(args.asr)
    print(json.dumps(compare(load_plan(args.dialogue), data), ensure_ascii=False, indent=2))
