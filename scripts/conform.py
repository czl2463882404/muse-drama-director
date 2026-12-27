"""按实片对照计划切点和重新入画的物件。只写离线复核页。"""
import argparse
from bisect import bisect_left
from html import escape
import json
from pathlib import Path

from continuity import breakdown
from fieldspec import load_plan, require
from quality import audio_metrics, audio_notes
from remake import detect
from review import probe, frame_times, run
from speech import compare, dialogue
from story import read_episode, compile_plan, SIZES


def align(planned, observed, window=1.5):
    """按顺序一对一配对。先最大化窗口内配对数，再最小化总绝对误差。"""
    n, m = len(planned), len(observed)
    matrix = [[(0, 0., "")] * (m+1) for _ in range(n+1)]
    for i, x in enumerate(planned, 1):
        for j, y in enumerate(observed, 1):
            options = [(*matrix[i-1][j][:2], "miss"), (*matrix[i][j-1][:2], "extra")]
            if abs(x-y) <= window:
                count, error, _ = matrix[i-1][j-1]
                options.append((count+1, error-abs(x-y), "pair"))
            matrix[i][j] = max(options)
    pairs, extras = {}, []
    while n or m:
        action = matrix[n][m][2]
        if not n or action == "extra":
            m -= 1
            extras.append(observed[m])
        elif not m or action == "miss":
            n -= 1
        else:
            n -= 1
            m -= 1
            pairs[n] = observed[m]
    return [dict(plan=x, found=pairs.get(i),
                 delta=round(pairs[i]-x, 4) if i in pairs else None)
            for i,x in enumerate(planned)], extras[::-1]


def audit(path, media, out, threshold=.23, asr=None, points=()):
    require(not out.exists(), "输出目录已存在")
    plan = read_episode(path)
    clips = compile_plan(plan, path.parent)
    script = breakdown(plan, clips)
    meta = probe(media)
    seconds = meta["seconds"]
    times = frame_times(meta)
    planned = [b["start"] for b in script["beats"] if b["cut"]]
    found = [b["in"] for b in detect(media, threshold)["candidates"][1:]]
    matches, extra = align(planned, found)
    audio = audio_metrics(meta)
    notes = audio_notes(audio, seconds)
    if abs(sum(c["duration"] for c in clips)-seconds) > 1/meta["fps"]:
        notes.append("成片长度偏离计划超过一帧，按实际剪辑校准时码")
    w,h = SIZES[plan["ratio"]]
    if abs(meta["width"]/meta["height"] - w/h) > .005:
        notes.append("成片画幅与工程不同，核对裁切")
    windows = []
    for b in script["beats"]:
        if not b["cut"]:
            continue
        match = next(m for m in matches if m["plan"] == b["start"])
        if match["delta"] is None or abs(match["delta"]) > .25:
            windows.append(dict(clip=b["clip"], beat=b["beat"], start=b["start"], end=b["end"],
                                action="先核对画面切点与台词，能挪剪点先挪，缺动作再局部补拍"))
    result = dict(review_windows=windows, media=media.name, size=[meta["width"],meta["height"]], seconds=seconds,
                  frames=len(times), fps=meta["fps"], threshold=threshold, cuts=matches,
                  unmatched=extra, audio=audio, warnings=notes, evidence=[])
    if asr:
        result["speech"] = compare(list(dialogue(clips)), load_plan(asr))
    lines = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1"><title>实片复核</title>',
             '<style>body{font:16px/1.7 system-ui;max-width:960px;margin:auto;padding:4vw;background:#142028;color:#e4ebea}section{display:flex;flex-wrap:wrap;gap:10px}figure{margin:0;width:min(41vw,218px)}img{width:100%}a,h2{color:#f6c589}p{overflow-wrap:anywhere}</style>',
             f'<h1>{escape(plan["title"])} · 实片复核</h1>',
             f'<p>{seconds:g} 秒 · {len(times)} 帧 · {meta["width"]} × {meta["height"]} · {meta["fps"]:g} fps · {audio.get("integrated_lufs","—")} LUFS</p>',
             '<p>切点为场景变化候选，±1.5 秒内按顺序配对。闪光可能误报，相似构图可能漏报。正数表示较晚。<a href="audit.json">测量结果</a></p>']
    for note in notes:
        lines.append(f"<p>{escape(note)}</p>")
    for match in matches:
        delta = match["delta"]
        label = f'{match["found"]:g} 秒（{delta:+.3f}）' if delta is not None else "窗口内未匹配"
        lines.append(f'<div>计划 {match["plan"]:g} 秒 → {label}</div>')
    lines.append('<p>未配对候选秒数　'+", ".join(map(str,extra))+'</p>')
    if asr:
        differences = result["speech"]["differences"]
        lines.append(f'<h2>对白核对</h2><p>词序差异 {len(differences)} 处。无说话人标签的行须复听。口型未判定。</p>')
        for e in differences:
            lines.append('<div>'+escape(" ".join(e["expected"])+" → "+" ".join(e["heard"]))+'</div>')
    require(all(0 <= t < seconds for t in points), "抽帧点超出实片")
    out.mkdir(parents=True)
    selected = set()

    def strip(title, values):
        indices = sorted({min(len(times)-1,bisect_left(times,t)) for t in values if 0 <= t < seconds})
        lines.append(f"<h2>{escape(title)}</h2><section>")
        for i in indices:
            name = f"f{i:05d}.jpg"
            selected.add(i)
            lines.append(f'<figure><a href="{name}"><img src="{name}" alt="帧 {i}"></a><figcaption>{times[i]:.3f} s · #{i}</figcaption></figure>')
        lines.append("</section>")
        result["evidence"].append(dict(label=title, frames=indices, seconds=[times[i] for i in indices]))
    if points:
        strip("指定时点 · 点击放大", points)
    for e in script["appearances"]:
        start,end = e["start"],e["end"]
        margin = min(.2,(end-start)/4)
        points = [start+margin, (start+end)/2, end-margin]
        if e["previous"]:
            points.insert(0, e["previous"]["end"]-margin)
        strip(f'{e["clip"]} / {e["beat"]} · {e["subject"]} · {e["before"]} → {e["after"]}',points)
        lines.append("<p>"+escape(e["anchor"]+" "+e["verify"])+"</p>")
    lines.append("<p>按计划时间取样。实拍切点偏移时用 --at 重新指定。逐帧检查手指、遮挡、破口、口型和字形，抽样本身不代表通过。</p></html>")
    # 一次顺序解码，按真实帧序号取样。避免每张图片从头解码。
    if selected:
        expr = "+".join(f"eq(n,{i})" for i in sorted(selected))
        run(["ffmpeg","-nostdin","-v","error","-n","-i",media.resolve(),"-map",f"0:{meta['index']}",
             "-vf",f"select='{expr}',scale=480:-2","-fps_mode","vfr","-q:v","2",out/"sample%05d.jpg"])
        for j,i in enumerate(sorted(selected),1):
            (out/f"sample{j:05d}.jpg").rename(out/f"f{i:05d}.jpg")
    (out/"audit.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    (out/"复核.html").write_text("\n".join(lines),encoding="utf8")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("episode", type=Path)
    p.add_argument("media", type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--threshold", type=float, default=.23)
    p.add_argument("--asr", type=Path)
    p.add_argument("--at", type=float, nargs="+", default=[])
    a = p.parse_args()
    audit(a.episode,a.media,a.out,a.threshold,a.asr,a.at)
    print(a.out/"复核.html")

