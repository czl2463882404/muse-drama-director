"""24 fps 精剪单，按实际解码帧裁切，出点不包含在内。"""
import argparse
import json
from pathlib import Path
from fieldspec import fields, load_plan, require, words, local_path
from ledger import file_hash
from review import probe, frame_times, edit


def check_events(cuts, events):
    require(isinstance(events,list) and events,"受保护事件需非空数组")
    last=-1
    for e in events:
        fields(e,"file in out reason","受保护事件")
        why=words(e.get("reason"),"事件说明")
        a,b=e.get("in"),e.get("out")
        require(type(a) is int and type(b) is int and 0<=a<b,"事件帧范围无效")
        found=[r for r in cuts if r["file"]==e.get("file") and r["in"]<b and a<r["out"]]
        require(len(found)==1 and found[0]["in"]<=a<b<=found[0]["out"],
                "事件缺失、截断或重复："+why)
        pos=found[0]["timeline_in"]+a-found[0]["in"]
        require(pos>=last,"事件调序："+why)
        last=pos


def assemble(sheet,out,events=None):
    rows=load_plan(sheet)
    require(isinstance(rows,list) and rows,"需要非空剪辑表")
    report=out.with_suffix(".edit.json")
    require(not report.exists(),"剪辑记录已存在")
    sources={}
    cuts=[]
    ranges=[]
    paths=[]
    cursor=0
    for row in rows:
        fields(row,"file in out reason replay sha256 protect","剪辑行")
        path=(sheet.parent/local_path(row["file"],"file")).resolve()
        if path not in sources:
            meta=probe(path)
            pts=frame_times(meta)
            require(abs(meta["fps"]-24)<.001 and all(abs(t-n/24)<.0001 for n,t in enumerate(pts)),
                    "按帧精剪需要 24 fps 恒帧率源片")
            sources[path]=(len(pts),file_hash(path))
        count,digest=sources[path]
        require(row.get("sha256",digest)==digest,"源片已经换版")
        a,b=row["in"],row["out"]
        require(type(a) is int and type(b) is int and 0<=a<b<=count,"剪辑帧越界")
        if "protect" in row:
            start,end=row["protect"]
            require(type(start) is int and type(end) is int and a<=start<end<=b,"切入对白或受保护动作")
        if any(digest==c["sha256"] and a<c["out"] and c["in"]<b for c in cuts):
            words(row.get("replay"),"重复使用同一帧需声明 replay 原因")
        cuts.append(dict(row,reason=words(row.get("reason"),"剪辑依据"),sha256=digest,
                         timeline_in=cursor,timeline_out=cursor+b-a))
        ranges.append((a/24,b/24))
        paths.append(path)
        cursor+=b-a
    if events is not None:
        check_events(cuts,load_plan(events))
    result=edit(paths,out,ranges=ranges)
    require(len(frame_times(probe(out)))==cursor,"输出帧数不同，请校准剪辑")
    result.update(frames=cursor,edits=cuts,retime="按新时间轴重排字幕后复核口型")
    with report.open("x",encoding="utf8") as f:
        json.dump(result,f,indent=2,ensure_ascii=False)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sheet",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--events",type=Path)
    try:
        print(json.dumps(assemble(**vars(p.parse_args())),ensure_ascii=False))
    except (ValueError,TypeError,KeyError,OSError) as e:
        p.error(str(e))
