"""单镜头慢放候选，静音，仅处理视频。保留每次检测供复核。"""
import argparse
import json
import subprocess
from pathlib import Path

from fieldspec import require
from measure40 import scan


def interpolate(path,a,b,total,out):
    meta=scan(path)
    require(0<=a<b<=meta["frames"] and 5<=b-a<total<=3*(b-a),"需 5 帧以上、1 至 3 倍慢放的单镜")
    require(not any(a<i<b for i in meta["cuts"]),"区间含疑似切点，请分镜处理")
    out.mkdir(parents=True,exist_ok=False)
    fps=meta["fps"]
    base=f"trim=start_frame={a}:end_frame={b},setpts=(PTS-STARTPTS)*{total-1}/{b-a-1},tpad=stop_mode=clone:stop_duration=1"
    # 使用细时间基以免先将插帧输入量化回原始帧间距。
    base=base.replace("setpts=","settb=1/90000,setpts=")
    result={}
    for label,op in (("repeat",f"fps={fps}"),("motion",f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1")):
        dest=out/(label+".mp4")
        subprocess.run(["ffmpeg","-v","error","-i",str(path),"-an","-vf",base+","+op+f",trim=end_frame={total}",
                        "-c:v","libx264","-preset","fast","-crf","15","-pix_fmt","yuv420p",str(dest)],check=True)
        data=scan(dest)
        require(data["frames"]==total,"插帧结果长度不符")
        result[label]=dict(sha256=data["sha256"],pairs=total-1,near=sum(x<data["threshold"] for x in data["mad"][1:]),
                           issues=data["issues"])
    result.update(approved=False,check="遮挡、脚底滑动、背景直线和边缘双影需复看，精剪后另按拟音表重新卡点")
    (out/"motion.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),"utf8")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path)
    p.add_argument("first",type=int)
    p.add_argument("end",type=int)
    p.add_argument("total",type=int)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print(interpolate(a.input,a.first,a.end,a.total,a.out))
