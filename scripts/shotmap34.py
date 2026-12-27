"""保留切镜、事件和对白三种不同粒度。无直接证据时不猜镜头对应关系。"""
from html import escape
import json
from fieldspec import require
from board import link


def compare(data,source,clips):
    result=[]
    seen=set()
    for shot in source.get("shots",[]):
        left,right=shot["in"],shot["out"]
        matches=[]
        for row in data["rows"]:
            events=[e["id"] for e in row["events"] if left<=e["at"]<right]
            cues=[c["id"] for c in row["original"] if c["start"]<right and c["end"]>left]
            if not (events or cues):
                continue
            key=(row["clip"],row["beat"])
            seen.add(key)
            matches.append(dict(clip=key[0],beat=key[1],events=events,cues=cues,
                                start=row["start"],end=row["end"],shot=row["shot"],line=row["line"]))
        result.append(dict(id=shot["id"],start=left,end=right,candidates=matches,
                           status="核对动作和构图" if matches else "无直接事件或对白，复核空镜、反应或遗漏"))
    scenes=[]
    for sid in dict.fromkeys(r["scene"] for r in data["rows"]):
        rows=[r for r in data["rows"] if r["scene"]==sid]
        a,b=rows[0]["source_start"],rows[-1]["source_end"]
        c,e=rows[0]["start"],rows[-1]["end"]
        scenes.append(dict(id=sid,source_seconds=b-a,target_seconds=e-c,
                           source_shots=sum(r["start"]<b and r["end"]>a for r in result) if result else None,
                           target_shots=sum(1 for r in rows if r["beat"]==1 or
                                            clips[r["clip"]]["beats"][r["beat"]-1].get("cut")),
                           speech_seconds=round(sum(r["estimated"] for r in rows),2)))
    return dict(scenes=scenes,shots=result,unmatched=[f'{r["clip"]}/{r["beat"]}' for r in data["rows"]
                if result and (r["clip"],r["beat"]) not in seen])


def export(data,source,clips,out,evidence):
    index={c["id"]:c["clip"] for c in clips}
    report=compare(data,source,index)
    (out/"shot-map.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")
    html=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
          '<title>原剧逐镜检视</title><style>body{max-width:980px;margin:auto;padding:4vw;background:#faf9f4;color:#142b34;font:16px/1.6 system-ui;overflow-wrap:anywhere}section{border-top:1px solid #b3bebe;padding:18px 0;display:grid;grid-template-columns:minmax(140px,26%) 1fr;gap:18px}img{max-width:100%;max-height:260px}a{color:#00655a}b{color:#a53923}small{display:block}h2{margin:0}p{margin:10px 0}@media(max-width:580px){section{display:block}}</style>',
          '<a href="逐场对照.html">逐场审读</a>　<a href="分镜.html">英文分镜</a><h1>原剧逐镜检视</h1>',
          '<p>按原剧事件时间与字幕相交区间关联英文拍。镜头跨场会在两场计数，候选切点、跨镜对白与静默反应需人工确认。英语时长为排练估算。</p>']
    for sc in report["scenes"]:
        html.append(f'<p><b>{escape(sc["id"])}</b>　原稿 {sc["source_seconds"]:g} 秒 / {sc["source_shots"] or "未测"} 镜　→　英文 {sc["target_seconds"]:g} 秒 / {sc["target_shots"]} 镜　·　对白 {sc["speech_seconds"]:g} 秒</p>')
    if not report["shots"]:
        html.append('<p>仅提供剧本，没有视频切镜证据。</p>')
    if report["unmatched"]:
        html.append('<p>待查英文拍　'+escape("、".join(report["unmatched"]))+'</p>')
    for row,shot in zip(report["shots"],source.get("shots",[])):
        html.append('<section><div>')
        if shot.get("frames") and evidence:
            sample=shot["frames"][len(shot["frames"])//2]
            path=(evidence/sample["image"]).resolve()
            require(path.is_relative_to(evidence.resolve()),"取样路径越界")
            if path.is_file():
                html.append(f'<img loading="lazy" alt="原剧取样" src="{escape(link(path,out))}"><small>样本 {sample["time"]:.3f} 秒</small>')
        html.append(f'</div><div><h2>{escape(row["id"])}　{row["start"]:g}–{row["end"]:g} 秒</h2><b>{row["status"]}</b>')
        for r in row["candidates"]:
            beat=index[r["clip"]]["beats"][r["beat"]-1]
            camera=beat.get("camera") or " / ".join(beat.get("craft",{}).get("move",{}).values())
            reason="、".join(r["events"]+["字幕 "+str(c) for c in r["cues"]])
            html.append(f'<p><a href="分镜.html#clip-{r["clip"]}">{r["clip"]} · 第 {r["beat"]} 拍　{r["start"]:g}–{r["end"]:g} 秒</a>　{escape(reason)}</p><div>{escape(r["shot"])} {escape(camera)}</div><div>{escape(r["line"] or "")}</div>')
        html.append('</div></section>')
    (out/"逐镜对照.html").write_text("\n".join(html)+"</html>",encoding="utf8")
