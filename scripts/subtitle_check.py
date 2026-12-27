"""用 FFmpeg 实际排印静态 ASS 每条字幕，在目标画布上量白字边界。"""
import argparse
import json
import re
import subprocess
from pathlib import Path
from fieldspec import load_plan, require


def measure(folder):
    meta = load_plan(folder/"quality.json")["captions"]
    w,h = meta["canvas"]
    left,right,bottom = meta["margins"]
    cues = meta["cues"]
    if not cues:
        return []
    # 一帧对应一条字幕，避免低采样率跳过短句。仅接受本工具的静态样式。
    src = (folder/"English.ass").read_text(encoding="utf-8-sig")
    import tempfile
    from speech import ass_time
    lines = src.splitlines()
    idx = 0
    for n, line in enumerate(lines):
        if line.startswith("Dialogue:"):
            cols = line.split(",", 9)
            cols[1:3] = [ass_time(idx), ass_time(idx+1)]
            lines[n] = ",".join(cols)
            idx += 1
    require(idx == len(cues), "字幕与拍表行数不符")
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp)/"check.ass").write_text("\n".join(lines)+"\n", encoding="utf-8")
        p = subprocess.run(["ffmpeg","-hide_banner","-nostdin","-f","lavfi","-i",
                f"color=black:s={w}x{h}:r=1:d={idx}", "-vf","ass=check.ass,bbox=min_val=48",
                "-f","null","-"],cwd=tmp,capture_output=True,check=True)
    matches = re.findall(rb"n:\s*(\d+).*?x1:\s*(\d+)\s+x2:\s*(\d+)\s+y1:\s*(\d+)\s+y2:\s*(\d+)",p.stderr)
    boxes = {int(n):list(map(int, coords)) for n,*coords in matches}
    result = []
    for n,cue in enumerate(cues):
        x,X,y,Y = boxes.get(n, [0,0,0,0])
        result.append(dict(clip=cue["clip"], start=cue["start"], bbox=[x,X,y,Y],
                       inside=left<=x<X<w-right and h*.1<y<Y<h-bottom))
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    results = measure(parser.parse_args().folder)
    print(json.dumps(results,indent=2))
    raise SystemExit(int(any(not r["inside"] for r in results)))
