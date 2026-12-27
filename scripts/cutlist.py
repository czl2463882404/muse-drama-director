"""本机镜头候选。默认 FFmpeg，可选 PySceneDetect 与 BCC 本地 shots。"""
from bisect import bisect_left
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

from fieldspec import require
from remake import detect


def bcc_cuts(path, cli):
    require(cli and cli.is_file(), "请用 --bcc 指向本机可信 bcc.cjs")
    node,ff,probe = (shutil.which(n) for n in ("node","ffmpeg","ffprobe"))
    require(node and ff and probe,"BCC 需要 Node 20+ 和本机 FFmpeg/FFprobe")
    with tempfile.TemporaryDirectory() as tmp:
        raw=subprocess.check_output([node, str(cli.resolve()), "shots",str(path.resolve()),
             "--cut-method","smart","--no-frames","--quiet","--data-dir",tmp,
             "--ffmpeg-path",ff,"--ffprobe-path",probe],encoding="utf-8",timeout=900)
    # 长镜补帧仅用于观察，不记为切镜。
    return [float(x["startSec"]) for x in json.loads(raw)["shots"]
            if x.get("kind") not in ("sample","coverage")]


def adaptive_cuts(path):
    from scenedetect import detect as detect_scenes, AdaptiveDetector
    return [float(start.seconds) for start,_ in detect_scenes(
        str(path.resolve()),AdaptiveDetector(min_scene_len=7))]


def intervals(candidates, seconds, times):
    """精确到原始 PTS。只合并相邻两帧内、来自不同检测器的同一候选。"""
    require(times and seconds>0, "空片源")
    points={}
    for source,values in candidates.items():
        for t in values:
            require(math.isfinite(t),"切点不是有限数")
            if not 0<t<seconds:
                continue
            i=bisect_left(times,t)
            if i==len(times) or (i and t-times[i-1]<times[i]-t):
                i-=1
            if i==0 or times[i]>=seconds:
                continue
            near=[j for j in range(i-2,i+3) if j in points and source not in points[j]]
            key=min(near,key=lambda j:(abs(j-i),j)) if near and i not in points else i
            points.setdefault(key,set()).add(source)
    indices=[0,*sorted(points)]
    return [dict(**{"in":times[idx],"out":times[indices[n+1]] if n+1<len(indices) else seconds},
                 detectors=sorted(points.get(idx,[])),
                 check="单一检测器命中，复查闪光或运镜" if idx and len(candidates)>1 and len(points[idx])==1 else "")
            for n,idx in enumerate(indices)]


def candidates(video, threshold, backend, cli):
    tests={}
    require(backend in ("ffmpeg","adaptive","bcc","compare"),"切镜方式无效")
    if backend in ("ffmpeg","compare"):
        tests["ffmpeg"]=[c["in"] for c in detect(video,threshold)["candidates"]]
    if backend in ("adaptive","compare"):
        tests["adaptive"]=adaptive_cuts(video)
    if backend=="bcc" or (backend=="compare" and cli):
        tests["bcc"]=bcc_cuts(video,cli)
    return tests



def mark_flash_candidates(video, shots, times, stream):
    """识别亮度尖峰后又回到近似构图的边界，仅提示，绝不删镜。"""
    groups = []
    for shot in shots[1:]:
        i = bisect_left(times, shot["in"])
        if i>=2 and i+3<len(times):
            groups.append((shot,list(range(i-2,i+4))))
    if not groups:
        return
    # 逐帧缩为 32×18 灰度。仅保留候选附近的像素，支持变帧率视频。
    wanted={n for _,indices in groups for n in indices}
    frames={}
    cmd=["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe",
         "-i",str(video.resolve()),"-map",f"0:{stream}","-vf","scale=32:18,format=gray",
         "-fps_mode","passthrough","-f","rawvideo","pipe:1"]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        n=0
        while True:
            pixels=proc.stdout.read(576)
            if not pixels:
                break
            if n in wanted and len(pixels)==576:
                frames[n]=pixels
            n+=1
    require(proc.returncode==0,"闪光复核无法解码")
    for shot,indices in groups:
        if not all(n in frames for n in indices):
            continue
        samples=[frames[n] for n in indices]
        before,after=samples[0],samples[-1]
        change=sum(abs(x-y) for x,y in zip(before,after))/576
        peak=max(abs(sum(buf)-sum(before))/576 for buf in samples[1:-1])
        blank=any(sum(v>=245 or v<=10 for v in buf) > .95*576 for buf in samples[1:-1])
        if change<18 and (peak>75 or (blank and peak>30)):
            shot["check"]="疑似闪白或瞬时遮挡，保留候选，复核前后构图"
