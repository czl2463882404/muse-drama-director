"""从已审听的本剧独白提取候选样本，默认不绑定、不上传。"""
import argparse
import math
import subprocess
import wave
from pathlib import Path
from fieldspec import require


def extract(source, out, start, seconds):
    require(math.isfinite(start) and start>=0 and 10<=seconds<=12,"选取 10–12 秒独白，起点非负")
    require(out.suffix.lower()==".wav" and not out.exists(),"输出需为新的 WAV")
    result=subprocess.run(["ffmpeg","-nostdin","-v","error","-ss",str(start),"-i",str(source.resolve()),
                           "-t",str(seconds),"-map","0:a:0","-ar","24000","-ac","1",
                           "-f","s16le","pipe:1"],stdout=subprocess.PIPE,check=True)
    require(abs(len(result.stdout)/48000-seconds)<0.03,"声样时长不足")
    require(any(result.stdout),"声样为全零静音")
    with out.open("xb") as stream, wave.open(stream,"wb") as w:
        w.setparams((1,2,24000,0,"NONE","NONE"))
        w.writeframes(result.stdout)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--start",type=float,required=True)
    parser.add_argument("--seconds",type=float,default=11)
    extract(**vars(parser.parse_args()))
    print("候选声样已提取，需复听人物、背景声和断句。")
