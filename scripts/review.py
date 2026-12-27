"""本地检查分镜时点、保留过审片头和拼接已选片段。需要 FFmpeg 和 FFprobe。"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from fractions import Fraction
import json
import math
from pathlib import Path
import subprocess
import sys

from story import SIZES, compile_plan, read_episode, require
from quality import audio_metrics, audio_notes, audio_summary, seam


def run(args):
    p = subprocess.run([str(a) for a in args], stdin=subprocess.DEVNULL,
                       capture_output=True, encoding="utf-8", errors="replace")
    require(p.returncode == 0, f"{args[0]} 出错：{p.stderr.strip()[-850:]}")
    return p.stdout


def probe(path):
    require(path.is_file(), f"文件不存在：{path}")
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", path.resolve()]))
    streams = data.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    require(video, f"无可用视频流：{path}")
    audio = next((s for s in streams if s["codec_type"] == "audio"), {})
    rate = video.get("avg_frame_rate", "0/0")
    if rate == "0/0":
        rate = video.get("r_frame_rate", "0/0")
    require(rate != "0/0" and Fraction(rate) > 0, "无法确认帧率")
    duration = float(video.get("duration") or data["format"].get("duration") or 0)
    require(0 < duration < math.inf, "无法确认视频时长")
    rotation = next((s["rotation"] for s in video.get("side_data_list", []) if "rotation" in s),
                    video.get("tags", {}).get("rotate", 0))
    return dict(path=str(path.resolve()), width=video["width"], height=video["height"],
                fps=float(Fraction(rate)), seconds=duration, index=video["index"],
                color=video.get("color_space"), transfer=video.get("color_transfer"),
                primaries=video.get("color_primaries"), rotation=int(rotation),
                audio=audio.get("codec_name"), audio_seconds=float(audio.get("duration") or 0))


def frame_times(meta):
    # 按解码后的显示顺序选帧，避免用时长乘标称帧率猜测尾帧。
    raw = run(["ffprobe", "-v", "error", "-select_streams", str(meta["index"]),
               "-show_frames", "-show_entries", "frame=best_effort_timestamp_time",
               "-of", "json", meta["path"]])
    frames = json.loads(raw).get("frames", [])
    require(frames and all("best_effort_timestamp_time" in f for f in frames), "缺少视频帧时间戳")
    times = [float(f["best_effort_timestamp_time"]) for f in frames]
    require(all(x <= y for x, y in zip(times, times[1:])), "显示时间戳不连续，请先检查源片")
    return [x - times[0] for x in times]


def inspect(path, out, clip=None, at=()):
    meta = probe(path)
    times = frame_times(meta)
    duration = meta["seconds"]
    warnings = []
    if not meta["audio"]:
        warnings.append("未检测到音轨，核对是否有意静音")
    elif meta["audio_seconds"] and abs(meta["audio_seconds"] - duration) > 0.08:
        warnings.append("音视频轨时长相差超过 80 毫秒，检查接缝")
    if abs(meta["fps"] - 24) > 0.01:
        warnings.append("平均帧率与官方 24 fps 不同")
    if meta["rotation"]:
        warnings.append("有旋转元数据，续拍前请将旋转应用到画面")
    wanted = {0, len(times) // 2, *range(max(0, len(times) - 3), len(times))}
    if clip:
        if abs(clip["duration"] - duration) > 2 / meta["fps"]:
            warnings.append(f"计划 {clip['duration']} 秒，实际 {duration:.3f} 秒")
        if SIZES[clip["ratio"]] != (meta["width"], meta["height"]):
            warnings.append(f"与 {clip['ratio']} 官方输出尺寸不同，复核构图和画幅")
        for left, right in clip["times"]:
            mid = (left + right) / 2
            if mid < duration:
                wanted.add(max(0, bisect_right(times, mid) - 1))
            if 0 < left < duration:
                n = bisect_right(times, left + 1e-7) - 1
                wanted.update((max(0, n-1), n, min(len(times)-1, n+1)))
    for t in at:
        require(0 <= t < duration, f"指定时点 {t:g} 超出视频范围")
        wanted.add(max(0, bisect_right(times, t + 1e-7) - 1))
    numbers = sorted(wanted)
    out.mkdir(parents=True, exist_ok=False)
    expr = "+".join(f"eq(n\\,{n})" for n in numbers)
    run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n", "-i", meta["path"],
         "-map", f"0:{meta['index']}", "-an", "-vf", "select=" + expr,
         "-fps_mode", "passthrough", "-start_number", "1", str(out.resolve() / "f%04d.png")])
    images = sorted(out.glob("f*.png"))
    require(len(images) == len(numbers), "输出帧数和计划不一致，检查源片时间戳")
    rows = [dict(index=n, seconds=round(times[n], 6), file=img.name) for n, img in zip(numbers, images)]
    sound = audio_metrics(meta)
    warnings.extend(audio_notes(sound, duration))
    report = dict(media=meta, audio=sound, warnings=warnings, decoded=len(times), frames=rows,
                  creative_review="待查看完整动作、角色细节、台词音色及接缝")
    (out / "frames.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"# {path.name}　抽帧复核", "", f"{duration:.3f} 秒　·　{len(times)} 帧　·　{meta['fps']:.3f} fps",
             "", audio_summary(sound), "", report["creative_review"], ""]
    lines.extend("- " + w for w in warnings)
    if clip:
        lines += ["", clip["clip"].get("check", ""), ""]
        for (a, b), beat, view in zip(clip["times"], clip["clip"]["beats"], clip["design"]["beats"]):
            lines.append(f"- {a:g}–{b:g} 秒　{beat['shot']} " + beat.get("camera", "") + " " + beat.get("line", ""))
            lines.extend(f"  - {k}　{v}" for k,v in view["labels"])
    for r in rows:
        lines.extend(["", f"### 第 {r['index']+1} 帧　{r['seconds']:.3f} 秒", "",
                      f"![抽帧 {r['index']+1}]({r['file']})"])
    (out / "检查.md").write_text("\n".join(lines), encoding="utf-8")
    return dict(report=str(out.resolve() / "检查.md"), sampled=len(rows), warnings=warnings)


def edit(paths, out, until=None, ranges=None):
    """对同规格素材做一次 SDR 粗剪。非同色彩空间的素材留给有色彩管理的流程。"""
    require(out.suffix.lower() == ".mp4" and not out.exists(), "请指定不存在的 MP4 输出文件")
    info = [probe(p) for p in paths]
    if ranges is not None:
        require(until is None and info and len(ranges)==len(info), "剪辑区间数错误")
        for m,(a,b) in zip(info,ranges):
            require(0<=a<b<=m["seconds"]+.00001, "剪辑入出点越界")
    elif until is not None:
        require(len(info) == 1 and 0 < until < info[0]["seconds"], "保留终点须位于源片内部")
    else:
        require(len(info) >= 2, "拼接至少需要两段视频")
    for key in ("width", "height", "color", "transfer", "primaries"):
        require(len({m[key] for m in info}) == 1, f"素材的 {key} 不一致，请先转换到相同尺寸和色彩空间")
    require(not any(m["rotation"] for m in info), "输入含旋转元数据，请先校正画面")
    require(info[0]["transfer"] not in {"smpte2084", "arib-std-b67"}, "请先把 HDR 转成统一的 SDR 工作副本")
    audio = any(m["audio"] for m in info)
    filters, sequence = [], []
    args = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n"]
    for i, m in enumerate(info):
        args += ["-i", m["path"]]
        length = until if until is not None else m["seconds"]
        start=0
        if ranges is not None:
            start,finish=ranges[i]
            length=finish-start
        filters.append(f"[{i}:{m['index']}]setpts=PTS-STARTPTS,trim=start={start}:duration={length},setpts=PTS-STARTPTS,"
                       f"fps=24,setsar=1,format=yuv420p[v{i}]")
        sequence.append(f"[v{i}]")
        if audio:
            track = (f"[{i}:a:0]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,apad"
                     if m["audio"] else "anullsrc=r=48000:cl=stereo")
            filters.append(f"{track},atrim=start={start}:duration={length},asetpts=PTS-STARTPTS[a{i}]")
            sequence.append(f"[a{i}]")
    filters.append("".join(sequence) + f"concat=n={len(info)}:v=1:a={int(audio)}[v]" + ("[a]" if audio else ""))
    args += ["-filter_complex", ";".join(filters), "-map", "[v]", "-c:v", "libx264", "-crf", "16"]
    if audio:
        args += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    for key, flag in (("color", "-colorspace"), ("transfer", "-color_trc"), ("primaries", "-color_primaries")):
        if info[0][key] and info[0][key] != "unknown":
            args += [flag, info[0][key]]
    out.parent.mkdir(parents=True, exist_ok=True)
    run(args + ["-movflags", "+faststart", out.resolve()])
    result = probe(out)
    expected = until if until is not None else sum(m["seconds"] for m in info)
    if ranges is not None:
        expected=sum(b-a for a,b in ranges)
    require(abs(result["seconds"] - expected) <= (len(info)+1) / 24, "输出时长偏差过大，请核对音视频时间戳")
    require(bool(result["audio"]) == audio, "音轨数量异常")
    return dict(output=str(out.resolve()), seconds=result["seconds"], audio=result["audio"],
                review="粗剪完成，待复查接缝声画" if until is None else "保留开头完成，待复查尾帧及声音切点")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="cmd", required=True)
    p = subs.add_parser("inspect", help="抽帧，标记时长、画幅和音轨异常")
    p.add_argument("file", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--plan", type=Path)
    p.add_argument("--clip")
    p.add_argument("--at", type=float, nargs="+", default=[])
    p = subs.add_parser("seam", help="比较两条片段的尾帧、首帧和音轨")
    p.add_argument("left", type=Path)
    p.add_argument("right", type=Path)
    p.add_argument("--kind", choices=("continue", "cut"), default="continue")
    p.add_argument("--out", required=True, type=Path)
    p = subs.add_parser("keep", help="保留开头，原片不动")
    p.add_argument("file", type=Path)
    p.add_argument("--until", type=float, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = subs.add_parser("join", help="按顺序拼接同规格片段")
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.cmd == "seam":
        return seam(probe(args.left), probe(args.right), args.out, args.kind, run, frame_times)
    if args.cmd == "keep":
        return edit([args.file], args.out, args.until)
    if args.cmd == "join":
        return edit(args.files, args.out)
    require(bool(args.plan) == bool(args.clip), "--plan 与 --clip 需一起提供")
    clip = None
    if args.plan:
        clips = compile_plan(read_episode(args.plan), args.plan.resolve().parent)
        clip = next((c for c in clips if c["id"] == args.clip), None)
        require(clip, f"找不到片段 {args.clip}")
    return inspect(args.file, args.out, clip, args.at)


if __name__ == "__main__":
    try:
        print(json.dumps(dict(ok=True, **main()), ensure_ascii=False, indent=2))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
