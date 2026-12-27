"""本地可打印分镜文档。视频只从计划中明确指定的预演文件读取。"""
from html import escape
import os
import json
from pathlib import Path
import re
from urllib.parse import quote

from story import EXTEND, MODES


def link(path, folder):
    try:
        return quote(Path(os.path.relpath(path, folder)).as_posix(), safe="/.")
    except ValueError:  # 不同盘符
        return path.as_uri()


def note(title, content, cls=""):
    return (f'<p class="{cls}"><strong>{title}</strong>　{escape(content)}</p>'
            if content else "")



def placement(src):
    marks = src.get("stage", {})
    if not marks:
        return ""
    locations = []
    for name, row in marks.items():
        x, y = row["at"]
        locations.append(
            f'<button type="button" class="actor" style="left:{x}%;top:{y}%" '
            f'aria-label="调整{escape(name)}站位" data-name="{escape(name)}" '
            f'data-mark="{escape(json.dumps(row, ensure_ascii=False))}">{escape(name)}</button>')
    return (f'<details class="stage" data-clip="{src["id"]}" open><summary>开场站位 · 俯视</summary>'
            '<div class="stagegrid"><div class="plot"><span>远景</span><span>镜头侧</span>'
            + "".join(locations) + '</div><div class="places">'
            '<p class="legend">拖动人物或聚焦后按方向键。上远下近，左右按开场机位。修改仅留在本页。</p>'
            '<ul></ul><div class="tools"><button type="button" class="save-stage">导出站位 JSON ↓</button>'
            '<button type="button" class="reset-stage">恢复原位</button></div>'
            '<p class="stage-hint" aria-live="polite"></p></div></div></details>')


def ledger(report, schedule):
    if not report:
        return ""
    html = []
    rows = report["assets"]
    if rows:
        html.append(f'<details class="ledger"><summary>素材与版本 · {len(rows)} 项</summary>')
        html.append('<div class="scroll"><table><thead><tr><th>资产</th><th>检查</th>'
                    '<th>依据</th><th>涉及片段</th></tr></thead><tbody>')
        for name, row in rows.items():
            css = "" if row["status"] in {"已找到", "文字设定"} else "pending"
            html.append(f'<tr><td>{escape(name)}</td><td class="{css}">{row["status"]}</td>'
                        f'<td>{escape("、".join(row["depends"]) or "独立")}</td>'
                        f'<td>{escape("、".join(row["clips"]) or "备用")}</td></tr>')
        html.append('</tbody></table></div></details>')
    if report.get("removed"):
        html.append(note("旧版已移除", "、".join(report["removed"]), "pending"))
    if schedule and schedule["changes"]:
        html.append('<details class="ledger" open><summary>连续性 · 全集时间</summary><ol class="events">')
        for row in schedule["changes"]:
            html.append(f'<li><a href="#clip-{row["clip"]}">{row["clip"]} · {row["absolute"]:g}s</a>'
                        f'　{escape(row["subject"])}　{escape(row["before"])} → {escape(row["after"])}</li>')
        html.append('</ol></details>')
    if schedule and schedule["dialogue"]:
        html.append('<p class="hint"><a href="排练时间.srt">排练台词</a> · 按分镜排时，成片后复听校准</p>')
    return "".join(html)

def dialogue_text(beat):
    cues = ["画外" if beat.get("offscreen") else "", beat.get("accent"), beat.get("delivery")]
    speaker = " · ".join(filter(None, [beat["speaker"], *cues]))
    return f"{speaker} 「{beat['line']}」"


def section(c, offset, folder):
    src = c["clip"]
    video = ""
    files = []
    for f in c["files"]:
        path = Path(f["path"])
        label = "上一段视频" if c["mode"] in EXTEND and f["index"] == 1 else f["tag"]
        if path.is_file():
            address = escape(link(path, folder))
            element = f'<a href="{address}">{escape(path.name)}</a>'
            if c["mode"] in ("previs", "motion") and f["index"] == 1:
                video = address
        else:
            element = f'<span class="pending">{escape(path.name)} · 待准备</span>'
        files.append(f'<li>{f["index"]:02}　{label}　{escape(f["name"])}　{element}</li>')
    html = [f'<section id="clip-{c["id"]}"><div class="bar"><h2><span class="index">{c["id"]}</span>{MODES[c["mode"]]}</h2>',
            f'<span class="mono">{offset:02} – {offset+c["duration"]:02} 秒</span></div>',
            f'<p class="goal">{escape(src.get("goal",""))}</p>']
    if "casebook" in c["design"]:
        from case_direction import panel
        html.append(panel(c["design"]["casebook"]))
    if "match" in src:
        m=src["match"]
        html.append(note("实拍接点",f"{m['previous']} · 末帧 #{m['index']} → {m['frame']}，复核起手动作与口型","camera"))
    html.append(placement(src))
    html.append(note("站位", " ".join(c["design"]["staging"]), "camera"))
    if c["design"]["enter"]:
        html.append(note("接入", "、".join(f"{k} · {v}" for k,v in c["design"]["enter"].items()), "camera"))
    if video:
        label = "动作参考 · 按比例对照" if c["mode"] == "motion" else "三维预演"
        html.append(f'<div class="duo"><figure><div><video src="{video}" controls playsinline preload="metadata" '
                    f'data-target="{c["duration"]}" aria-label="{label}"></video><div class="tools">'
                    f'<span class="status">{label} · 点时间可单独播放这一拍</span>'
                    '<button class="play-all" type="button">从头连播 ↺</button></div></div></figure>')
    text_only = not video and "casebook" in c["design"]
    if text_only:
        html.append('<div class="tools rehearsal"><button type="button" class="read-all">按拍排练</button> '
                    '<button type="button" class="read-stop" disabled>停止</button> '
                    '<span role="status">文字计时 · 无声画</span></div>')
    html.append('<div>')
    for b, (l, r), card in zip(src["beats"], c["times"], c["design"]["beats"]):
        time = f'{l:g} – {r:g} 秒'
        mark = f'<span class="clock">{time}</span>'
        if video or text_only:
            mark = f'<button type="button" class="clock" data-a="{l}" data-b="{r}">▶　{time}</button>'
        cut = '<span class="cut">切镜</span>' if b.get("cut") else ""
        frame = f'〔{escape(b["frame"])}〕' if "frame" in b else ""
        html.append(f'<div class="beat">{mark}<div><p>{frame}{escape(b["shot"])}{cut}</p>')
        html.append(note("机位", b.get("camera"), "camera"))
        for label, detail in card["labels"]:
            cls = "edit-note" if label.startswith(("后期", "剪辑")) else "visual"
            html.append(note(escape(label), detail, cls))
        for key, label in (("uses","依据"), ("learns","获知"), ("forgets","遗忘")):
            for who, facts in b.get(key,{}).items():
                html.append(note(label, who+" · "+"、".join(facts),"camera"))
        if "line" in b:
            text = dialogue_text(b)
            html.append(f'<p class="dialogue">{escape(text)}</p>')
            html.append(note("对译", b.get("zh"), "camera"))
        html.append(note("声音", b.get("fx"), "fx"))
        html.append('</div></div>')
    html.append('</div>')
    if video:
        html.append('</div>')
    html.append('<div class="checks">')
    for key, label in [("start", "开场"), ("end_frame", "目标尾帧"), ("sound", "声场"),
                       ("copy_audio", "原声"), ("check", "验收")]:
        html.append(note(label, src.get(key)))
    html += [note("提醒", w, "pending") for w in c["warnings"]]
    html.append('</div>')
    if files:
        html.append('<details open><summary>附件顺序</summary><ul class="files">' + "".join(files) + "</ul></details>")
    html.append(f'<details><summary>Muse Video 2 完整指令</summary><pre>{escape(c["request"])}</pre></details></section>')
    return "".join(html)


def document(plan, clips, folder, report=None, schedule=None):
    template = (Path(__file__).resolve().parents[1] / "assets" / "board.html").read_text(encoding="utf-8")
    length = beats = 0
    sections = [ledger(report, schedule)]
    if plan.get("production",{}).get("storyboards")=="auto":
        sections.insert(0,'<p><a href="电影分镜.html">查看电影分镜首帧、定妆依赖与视频指令</a></p>')
    for c in clips:
        sections.append(section(c, length, folder))
        length += c["duration"]
        beats += len(c["times"])
    look = " ".join(filter(None, (plan.get("style_prompt"), plan.get("look"))))
    tokens = dict(TITLE=escape(plan["title"]), LOOK=escape(look),
                  META=f'{plan["ratio"]}　/　{len(clips)} 段　/　{beats} 拍　/　{length} 秒',
                  SECTIONS="\n".join(sections))
    return re.sub("%%([A-Z]+)%%", lambda m: tokens[m[1]], template)
