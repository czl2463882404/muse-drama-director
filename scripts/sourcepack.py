"""从一集本地视频提取可追溯的镜头、字幕与台词证据，全程离线。"""
import argparse
from bisect import bisect_left
from html import escape
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

from fieldspec import require
from ledger import file_hash
from cutlist import candidates, intervals, mark_flash_candidates
from review import frame_times, probe, run


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n", encoding="utf8")


def subtitles(text):
    """读取 SRT / WebVTT，保留重叠字幕和多行文本。"""
    stamp = r"((?:\d+:)?\d{2}:\d{2}[,.]\d{3})"
    def seconds(value):
        parts = value.replace(",", ".").split(":")
        require(all(float(v)<60 for v in parts[-2:]), "字幕分秒需小于 60")
        return round(sum(float(v)*60**i for i,v in enumerate(reversed(parts))),3)
    rows = []
    for block in re.split(r"\n[ \t]*\n+",text.replace("\r\n","\n").replace("\r","\n")):
        require(block.count("-->")<=1,"多条字幕间缺少空行，请检查时间轴")
        match = re.search(stamp+r"[ \t]+-->[ \t]+"+stamp+r"[^\n]*\n",block)
        if not match:
            require("-->" not in block, "字幕时间格式错误")
            continue
        start,end = map(seconds,match.groups())
        value = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", block[match.end():]).strip()
        require(start < end and value, "字幕时段或文本为空")
        rows.append(dict(start=start,end=end,text=value))
    require(rows, "没有可读的字幕")
    return sorted(rows,key=lambda x:x["start"])


def find_model():
    root = Path.home()/".cache/huggingface/hub"
    for size in ("medium","small","base","tiny"):
        for file in sorted(root.glob(f"models--Systran--faster-whisper-{size}/snapshots/*/model.bin")):
            if file.is_file() and (file.parent/"tokenizer.json").is_file():
                return file.parent


def transcribe(video, model):
    from faster_whisper import WhisperModel
    require(model and (model/"model.bin").is_file() and (model/"tokenizer.json").is_file(),
            "需要已安装的本地多语种 faster-whisper 模型")
    engine = WhisperModel(str(model.resolve()),device="cpu",compute_type="int8",
                          cpu_threads=6,local_files_only=True)
    segments,_ = engine.transcribe(str(video.resolve()),language="zh",beam_size=4,
                                   word_timestamps=True,condition_on_previous_text=False,
                                   vad_filter=True)
    rows=[]
    for seg in segments:
        if seg.text.strip() and seg.end>seg.start:
            rows.append(dict(start=round(seg.start,3),end=round(seg.end,3),text=seg.text.strip(),
                             words=[dict(start=w.start,end=w.end,text=w.word,score=round(w.probability,3))
                                    for w in (seg.words or [])]))
    return rows


def transcript(video, meta, srt, model, notes):
    if not srt:
        srt = next((video.with_suffix(ext) for ext in (".srt",".vtt")
                    if video.with_suffix(ext).is_file()),None)
    if srt:
        try:
            text=srt.read_text("utf-8-sig")
        except UnicodeDecodeError:
            text=srt.read_text("gb18030")
        return "sidecar",subtitles(text)
    sub = subprocess.run(["ffmpeg","-v","error","-nostdin","-protocol_whitelist","file,pipe",
                          "-i",str(video.resolve()),"-map","0:s:0","-f","srt","pipe:1"],
                         capture_output=True)
    if sub.returncode==0 and sub.stdout.strip():
        return "embedded",subtitles(sub.stdout.decode("utf-8-sig"))
    if meta["audio"]:
        model = model or find_model()
        if model:
            try:
                notes.append("本地 ASR 初稿。人名、数字、否定词与说话人须对照声音和画面。")
                return "asr",transcribe(video,model)
            except (ImportError,OSError,RuntimeError,ValueError) as exc:
                notes.append(f"本地转写失败：{exc}")
        else:
            notes.append("没有本地多语种权重，未下载。")
    return "none",[]


def sample_frames(meta, shots, folder, interval, times):
    selected=set()
    for row in shots:
        a,b=row["in"],row["out"]
        start=min(len(times)-1,bisect_left(times,a-1e-5))
        last=min(len(times)-1,max(start,bisect_left(times,b-1e-5)-1))
        targets=[a+(b-a)*r for r in (.12,.5,.88)]
        targets.extend(a+i*interval for i in range(1,math.ceil((b-a)/interval)))
        ids=sorted({max(start,min(last,bisect_left(times,t))) for t in targets})
        if row is shots[-1] and last not in ids:
            ids.append(last)
        row["frames"]=[dict(time=times[i],image=f"frames/{i:06}.jpg") for i in ids]
        selected.update(ids)
    directory=folder/"frames"
    directory.mkdir()
    # 使用滤镜文件，长集也不受 Windows 命令行长度限制。
    expr="+".join(f"eq(n,{i})" for i in sorted(selected))
    with tempfile.TemporaryDirectory() as work:
        vf=Path(work)/"frames.txt"
        vf.write_text(f"select='{expr}',scale='min(640,iw)':-2",encoding="ascii")
        cmd=["ffmpeg","-v","error","-nostdin","-n","-protocol_whitelist","file,pipe",
             "-i",meta["path"],"-map",f"0:{meta['index']}"]
        output=["-fps_mode","vfr","-q:v","3",directory/"raw%06d.jpg"]
        if len(expr)<14000:
            run(cmd+["-vf",vf.read_text("ascii")]+output)
        else:
            try:
                run(cmd+["-/filter:v",vf]+output)
            except ValueError as exc:
                if "Unrecognized option" not in str(exc):
                    raise
                run(cmd+["-filter_script:v",vf]+output)
    for idx,i in enumerate(sorted(selected),1):
        (directory/f"raw{idx:06}.jpg").rename(directory/f"{i:06}.jpg")


def read_text_frames(out, shots):
    import cv2
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR
    engine=RapidOCR(intra_op_num_threads=3,inter_op_num_threads=1)
    for shot in shots:
        for frame in shot["frames"]:
            img=cv2.imdecode(np.fromfile(out/frame["image"],dtype=np.uint8),cv2.IMREAD_COLOR)
            found,_=engine(img)
            frame["ocr"]=[dict(text=item[1],confidence=round(float(item[2]),3))
                          for item in (found or []) if float(item[2])>=.55]


def source_page(data):
    html=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
          '<title>原片拆解</title><style>body{font:16px/1.65 system-ui;margin:auto;padding:3vw;max-width:1120px;background:#141f25;color:#e5edee;overflow-wrap:anywhere}a,h2{color:#ffd191}section{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr))}figure{margin:0}img{width:100%;max-height:360px;object-fit:contain}small{color:#bce1cd}</style>',
          f'<h1>第 {data["episode"]} 集 · {escape(data["name"])}</h1>',
          f'<p>{data["seconds"]:g} 秒 · {len(data["shots"])} 个切镜候选区间 · {len(data["cues"])} 条字幕或转写 · {data["method"]}</p>',
          '<p>镜头候选用于找画面。场次、动作、说话人和反转以原片复核为准。</p>']
    html.extend(f'<p>{escape(note)}</p>' for note in data["notes"])
    for shot in data["shots"]:
        html.append(f'<h2 id="{shot["id"]}">{shot["id"]}　{shot["in"]:g}–{shot["out"]:g} 秒</h2><small>{escape(" + ".join(shot.get("detectors", [])))}　{escape(shot.get("check",""))}</small><section>')
        for frame in shot["frames"]:
            label=" / ".join(w["text"] for w in frame.get("ocr",[]))
            html.append(f'<figure><a href="{frame["image"]}"><img loading="lazy" alt="原片取样" src="{frame["image"]}"></a>'
                        f'<figcaption>{frame["time"]:.2f} 秒　{escape(label)}</figcaption></figure>')
        html.append('</section>')
        for idx in shot["cues"]:
            c=data["cues"][idx-1]
            html.append(f'<div><small>#{idx} · {c["start"]:g}–{c["end"]:g}</small>　{escape(c["text"])}</div>')
    return "\n".join(html+["</html>"])


def ingest(video, out, episode=1, srt=None, model=None, threshold=.22, interval=1.5, ocr=False, backend="ffmpeg", bcc=None):
    require(type(episode) is int and episode>0 and .25<=interval<=10,"集号或抽样间隔无效")
    require(not out.exists(),"请为这一集指定新目录")
    meta=probe(video)
    seconds=meta["seconds"]
    times=frame_times(meta)
    methods=candidates(video,threshold,backend,bcc)
    shots=intervals(methods,seconds,times)
    notes=[]
    method,cues=transcript(video,meta,srt,model,notes)
    for i,c in enumerate(cues,1):
        c["id"]=i
        if c["end"]>seconds+.1:
            notes.append(f"第 {i} 条超出片长，核实片源和字幕版本。")
    for i,shot in enumerate(shots,1):
        if shot["out"]-shot["in"]<.2:
            shot["check"]="极短变化，核对闪白、插帧或有意快切"
        shot.update(id=f"K{i:03}",cues=[c["id"] for c in cues
                    if c["start"]<shot["out"] and shot["in"]<c["end"]])
    if backend=="compare":
        mark_flash_candidates(video,shots,times,meta["index"])
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder=Path(tmp)/"source"
        folder.mkdir()
        sample_frames(meta,shots,folder,interval,times)
        if ocr or not cues:
            try:
                read_text_frames(folder,shots)
                notes.append("画面文字为抽样 OCR，需排除水印、片名和误识别。")
            except (ImportError,OSError,RuntimeError,ValueError) as exc:
                notes.append(f"OCR 未完成：{exc}")
        if not cues:
            notes.append("无可靠时轴对白，需读画面文字和复听，不能推断为无对白。")
        data=dict(format="source-1",episode=episode,name=video.name,sha256=file_hash(video),
                  seconds=seconds,width=meta["width"],height=meta["height"],fps=meta["fps"],
                  rotation=meta["rotation"],detectors=list(methods),method=method,cues=cues,shots=shots,notes=notes)
        save(folder/"source.json",data)
        (folder/"原片拆解.html").write_text(source_page(data),encoding="utf8")
        folder.rename(out)
    return dict(submitted=False,episode=episode,seconds=seconds,shots=len(shots),method=method,
                cues=len(cues),frames=sum(len(x["frames"]) for x in shots),notes=notes)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video",type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--episode",type=int,default=1)
    p.add_argument("--srt",type=Path)
    p.add_argument("--model",type=Path)
    p.add_argument("--threshold",type=float,default=.22)
    p.add_argument("--interval",type=float,default=1.5)
    p.add_argument("--ocr",action="store_true")
    p.add_argument("--backend",choices=["ffmpeg","adaptive","bcc","compare"],default="ffmpeg")
    p.add_argument("--bcc",type=Path)
    try:
        print(json.dumps(ingest(**vars(p.parse_args())),ensure_ascii=False))
    except (ValueError,OSError,ImportError,subprocess.SubprocessError) as exc:
        p.error(str(exc))

