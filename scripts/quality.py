"""用 FFmpeg 在本地测量声音与接缝。只报告可复核的信号，不作艺术判断。"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from fieldspec import require


def audio_metrics(meta):
    if not meta["audio"]:
        return {"present": False}
    p = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-v", "info",
                        "-protocol_whitelist", "file,pipe", "-i", meta["path"], "-map", "0:a:0",
                        "-af", "silencedetect=n=-50dB:d=0.25,ebur128=peak=true:framelog=verbose",
                        "-vn", "-f", "null", "-"], capture_output=True, encoding="utf-8", errors="replace")
    require(not p.returncode, "音频检查失败：" + p.stderr[-490:])
    summary = p.stderr.rsplit("Summary:", 1)[-1]

    def metric(pattern):
        match = re.search(pattern, summary)
        return float(match[1]) if match else None

    silence = []
    begin = None
    for mark, sec in re.findall(r"silence_(start|end):\s*([0-9e.+-]+)", p.stderr):
        if mark == "start":
            begin = float(sec)
        elif begin is not None:
            silence.append([round(begin, 3), round(float(sec), 3)])
            begin = None
    if begin is not None:
        silence.append([round(begin, 3), meta["audio_seconds"] or meta["seconds"]])
    return dict(present=True, integrated_lufs=metric(r"\bI:\s*(-?\d+\.?\d*)\s+LUFS"),
                true_peak_db=metric(r"Peak:\s*(-?\d+\.?\d*)\s+dB"),
                silence=silence)


def audio_summary(metrics):
    if not metrics["present"]:
        return "没有音轨"
    loud, peak = metrics["integrated_lufs"], metrics["true_peak_db"]
    text = f"整段响度 {loud:g} LUFS" if loud is not None and loud > -70 else "未测得有效整段响度"
    if peak is not None:
        text += f"，真峰值 {peak:g} dBTP"
    return text + f"，检测到 {len(metrics['silence'])} 个低声区间"


def audio_notes(metrics, seconds):
    notes = []
    if not metrics["present"]:
        return notes
    if metrics["true_peak_db"] is not None and metrics["true_peak_db"] >= -0.5:
        notes.append("真峰值接近或超过 0 dBTP，复听突发声并给最终混音留余量")
    for start, end in metrics["silence"]:
        if start < .03 and end >= seconds - .05:
            notes.append("整段近于无声，确认是否有意")
        elif end >= seconds - .05:
            notes.append(f"末尾约 {end-start:g} 秒近于无声，续拍前核对环境声是否应延续")
    return notes


def seam(left, right, out, kind, run, frame_times):
    """提取真实相邻帧，比较画面差异与两边整段响度。"""
    samples, values, pictures = [], [], []
    warnings = []
    out = Path(out)
    require(not out.exists(), f"目录已存在：{out}")
    for m, last in ((left, True), (right, False)):
        times = frame_times(m)
        require(len(times) >= 3, "接缝两侧都需要至少三个可解码帧")
        n = len(times) - 3 if last else 0
        samples.append(dict(media=m, seconds=times[n:n+3], audio=audio_metrics(m)))
        common = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n",
                  "-protocol_whitelist", "file,pipe", "-i", m["path"],
                  "-map", f"0:{m['index']}", "-an", "-vf"]
        select = f"select=between(n\\,{n}\\,{n+2}),"
        proc = subprocess.run(common + [select + "scale=96:54:flags=area,format=rgb24",
                              "-fps_mode", "passthrough", "-frames:v", "3", "-f", "rawvideo", "pipe:1"],
                              capture_output=True)
        stride = 96*54*3
        require(proc.returncode == 0 and len(proc.stdout) == stride*3, "无法提取接缝图像")
        values += [proc.stdout[i*stride:(i+1)*stride] for i in range(3)]
        pictures.append(common + [select + "scale=480:270:force_original_aspect_ratio=decrease,"
                                   "pad=480:270:(ow-iw)/2:(oh-ih)/2,setsar=1,tile=3x1",
                                   "-frames:v", "1"])
    distances = [round(sum(abs(x-y) for x,y in zip(a,b))/len(a), 2) for a,b in zip(values,values[1:])]
    near = (distances[0]+distances[1]+distances[3]+distances[4])/4
    if kind == "continue":
        if distances[2] > max(14, near*3):
            warnings.append("接点的画面变化明显大于相邻帧，检查跳位、重绘和明暗突变")
        if distances[2] < 0.5 and near > 1:
            warnings.append("接点两帧近似相同，检查是否多停了一帧")
    for k in ("width", "height", "fps", "rotation", "color", "transfer", "primaries"):
        if left[k] != right[k]:
            warnings.append(f"两侧 {k} 不一致，检查格式与色彩转换")
    a, b = [s["audio"] for s in samples]
    if a["present"] != b["present"]:
        warnings.append("只有一侧有音轨")
    if a.get("integrated_lufs") is not None and b.get("integrated_lufs") is not None:
        if abs(a["integrated_lufs"]-b["integrated_lufs"]) > 4:
            warnings.append("整段响度相差超过 4 LU，请听接点附近，确认是否为有意的强弱变化")
    if any(end > left["seconds"]-.05 for _,end in a.get("silence",[])) or any(
            start < .05 for start,_ in b.get("silence",[])):
        warnings.append("接缝附近有低声区间，核对气口或环境声")
    out.mkdir(parents=True, exist_ok=False)
    for cmd, filename in zip(pictures, ("tail.png","head.png")):
        run(cmd + [out.resolve()/filename])
    run(["ffmpeg","-v","error","-nostdin","-n","-i",out.resolve()/"tail.png",
         "-i",out.resolve()/"head.png","-filter_complex","vstack","-frames:v","1",out.resolve()/"接缝.png"])
    data = dict(mode=kind, clips=samples, mean_rgb_delta=distances, warnings=warnings)
    (out/"seam.json").write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding="utf-8")
    lines = ["# 接缝复核", "", "连续动作" if kind == "continue" else "有意切镜，画面差值只做记录",
             "", "上排是左片尾三帧，下排是右片首三帧，从左向右阅读。", "", "![六帧对照](接缝.png)", ""]
    for sample in samples:
        lines.append(f"- {Path(sample['media']['path']).name}　{audio_summary(sample['audio'])}")
    lines += ["", f"接点像素平均绝对差 {distances[2]}，相邻帧均值 {near:.2f}（0–255）。",
              "", "需查看接点前后动作是否重播、人物和道具位置是否接得上，并复听有无断字。", ""]
    lines += ["- " + w for w in warnings]
    (out/"接缝.md").write_text("\n".join(lines), encoding="utf-8")
    return dict(report=str(out.resolve()/"接缝.md"), warnings=warnings, mean_rgb_delta=distances)
