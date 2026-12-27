"""原片切点候选和已审阅的本土化重排表。"""
import argparse
import json
import re
import subprocess
from datetime import date
from pathlib import Path

from fieldspec import require, words
from en_prompt import assert_english


def detect(path, threshold=.32):
    require(path.is_file() and 0 < threshold < 1, "需本地视频和 0–1 之间的阈值")
    src = str(path.resolve())
    meta = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                      "-select_streams", "v:0", "-show_entries", "format=duration:stream=width,height",
                      "-of", "json", src]))
    seconds = float(meta["format"]["duration"])
    proc = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-protocol_whitelist", "file,pipe",
          "-i", src, "-vf", f"setpts=PTS-STARTPTS,scale=320:-2,select='gt(scene,{threshold})',showinfo",
          "-an", "-f", "null", "-"], stderr=subprocess.PIPE, check=True)
    cuts = sorted({0., seconds, *(float(x) for x in re.findall(rb"pts_time:([0-9.eE+-]+)", proc.stderr)
                                 if 0 < float(x) < seconds)})
    return dict(source=src, seconds=seconds, size=meta["streams"][0],
                candidates=[{"in":a, "out":b} for a,b in zip(cuts,cuts[1:])])


def plan_remake(prod, clips):
    m = prod["remake"]
    require(m["rights"] in ("owned", "licensed", "pending"), "缺少片源授权")
    if m["rights"] == "licensed":
        words(m.get("license_record"), "授权记录")
        require(date.fromisoformat(m["expires"]) >= date.today(), "授权到期")
    words(m["source"], "原片")
    require(isinstance(m["locale_diff"], dict) and m["locale_diff"], "缺本土化改写")
    rows = []
    base = 0
    for clip, seg in zip(clips, m["segments"], strict=True):
        require(seg["clip"] == clip["id"], "按成片顺序为每段绑定源区间")
        start, end = seg["in"], seg["out"]
        require(0 <= start < end <= m.get("source_seconds", 1e7), "原片区间错误")
        ref = seg["video_ref"]
        require(type(ref) is bool and ref == bool(clip["clip"].get("source")), "视频参考与片段附件不符")
        require(not ref or 4 <= end-start <= 30, "参考片须裁成 4–30 秒")
        assert_english(words(seg["inherit"], "动作与机位"))
        rows.append(dict(**seg, target_start=base, target_end=base+clip["duration"],
                         time_scale=round(clip["duration"]/(end-start), 4)))
        base += clip["duration"]
    reuse = sum(r["target_end"]-r["target_start"] for r in rows if r["video_ref"])
    return dict(source=m["source"], rights=m["rights"], locale_diff=m["locale_diff"], retime_plan=rows,
                reference_output_seconds=reuse, coverage=round(reuse/base,4))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--threshold", type=float, default=.32)
    args = p.parse_args()
    print(json.dumps(detect(args.video, args.threshold), ensure_ascii=False, indent=2))
