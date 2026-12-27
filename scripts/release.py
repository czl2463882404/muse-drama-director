"""V3 英文发行包。只写新目录，不调用生成服务。"""
import argparse
import json
import re
import shutil
from html import escape
from pathlib import Path

import director
from continuity import breakdown, rehearsal
from en_prompt import assert_english, english
from fieldspec import require, words
from ledger import asset_report
from remake import plan_remake
from speech import captions, dialogue
from story import SIZES, read_episode, compile_plan


def metadata(plan, clips):
    p = plan["production"]
    pub = p["publish"]
    for k in ("genre", "market", "platform", "hook", "conflict", "cliffhanger"):
        words(p.get(k), k)
    require(p["route"] in ("A", "B") and ("remake" in p) == (p["route"] == "A"), "制作路线不符")
    require(type(p["episodes"]) is int and p["episodes"] > 0, "季集数无效")
    require(isinstance(p["rights"], list) and p["rights"], "缺少权利清单")
    for claim in p["rights"]:
        words(claim, "rights")
    require(pub["ai_disclosure"] is True, "发行包需标明 AI 披露")
    require(isinstance(pub["tags"], list) and pub["tags"], "缺少标签")
    for s in [pub["title"], pub["caption"], pub["cover_a"], pub["cover_b"], *pub["tags"]]:
        assert_english(words(s, "publish"))
    require(pub["cover_a"] != pub["cover_b"], "两张封面需要不同测试变量")
    deny = ["Taylor Swift", "Tom Cruise", "Disney", "Marvel", "Coca-Cola", *p.get("review_terms", [])]
    content = "\n".join([json.dumps(pub, ensure_ascii=False), *(c["request"] for c in clips),
                         *(a.get("draw","") for a in plan.get("assets",{}).values())])
    for term in deny:
        require(not re.search(r"\b"+re.escape(words(term,"review_terms"))+r"\b", content, re.I),
                f"命中复核词 {term}，请审阅后重新编写")
    covers = [f"Create a 9:16 cover for the episode. {plan.get('style_prompt') or plan.get('look','')} {pub[k]}"
              for k in ("cover_a","cover_b")]
    for prompt in covers:
        assert_english(prompt)
    tt = dict(**pub, cover_prompts=covers, post="\n".join((pub["caption"]," ".join(pub["tags"]))),
              reframe=plan["ratio"]!="9:16")
    tt["first_frame"] = clips[0]["clip"]["beats"][0]["shot"]
    tt["description"] = assert_english(p["conflict"])
    tt["end_question"] = assert_english(p["cliffhanger"])
    return dict(tiktok=tt, ttdc=dict(title=pub["title"], locale=plan["locale"], market=p["market"],
                episodes=p["episodes"], seconds=p["seconds"], rights=p["rights"], synopsis=p["conflict"],
                status="Draft only. Verify partner eligibility, rights and current delivery terms."),
                youtube=dict(title=pub["title"], description=pub["caption"], shorts_reframe=tt["reframe"],
                compilation=dict(ratio="16:9", title=pub["title"].split("|")[0].strip()+" | Season 1",
                episode_starts_if_equal=[i*p["seconds"] for i in range(p["episodes"])],
                note="Conform to the approved edit. Recompose vertical shots. Re-time subtitles.")))


def build(path, out, baseline=None):
    plan = read_episode(path)
    p = plan["production"]
    require(english(plan) and "locale" in plan, "发行包需英文 locale")
    clips = compile_plan(plan, path.parent)
    length = sum(c["duration"] for c in clips)
    require(length == p["seconds"], f"计划 {p['seconds']} 秒，实际 {length} 秒")
    ratio = plan["ratio"]
    require(ratio in ("9:16","16:9"), "发行包支持 9:16 和 16:9")
    vertical = ratio == "9:16"
    pub = metadata(plan, clips)
    assets = asset_report(plan, clips, path.parent, baseline)
    rows = list(dialogue(clips))
    srt, ass, safe = captions(rows, vertical)
    missing = sorted({f["name"] for c in clips for f in c["files"] if not Path(f["path"]).is_file()})
    missing = sorted(set(missing) | {k for k, r in assets["assets"].items()
                                      if r["clips"] and r["status"] in ("待准备", "上游缺失")})
    for c in clips:
        for name, status in director.reminders(assets).items():
            if c["id"] in assets["assets"][name]["clips"]:
                c["warnings"].append(f"{name} · {status}")
        c["warnings"].extend(f"{x} 已改变，复核视觉连续性" for x in assets["context_changes"])
    review = breakdown(plan, clips)
    warnings = list(review["editorial"])
    if p["platform"].lower() == "tiktok" and (not vertical or not 60 <= length <= 90):
        warnings.append("核对 TikTok 构图及 60–90 秒项目目标")
    for r in rows:
        if r["overflow"]:
            warnings.append(f"{r['clip']} {r['start']:g}s {r['speaker']} 超时，缩句或延长反应拍")
    warnings.extend(f"{q['clip']} {q['start']:g}s 字幕需缩句或重新分行" for q in safe["cues"] if q["review"])
    media = []
    for c in clips:
        for item in c["files"]:
            if item["kind"] != "Video":
                continue
            source = Path(item["path"])
            entry = dict(clip=c["id"], name=item["name"], mode=c["mode"], status="未测量")
            media.append(entry)
            if source.is_file() and shutil.which("ffprobe"):
                from review import probe
                from subprocess import CalledProcessError
                try:
                    meta = probe(source)
                    size = (meta["width"],meta["height"])
                    issues = []
                    if source.suffix.lower() not in (".mp4",".mov") or meta["rotation"]:
                        issues.append("容器或旋转标记")
                    if size not in SIZES.values() or (c["mode"] in ("continue","cut","previs") and size != SIZES[ratio]):
                        issues.append("尺寸")
                    if meta["fps"] != 24 or not 4 <= meta["seconds"] <= 30:
                        issues.append("帧率或时长")
                    if c["mode"] == "previs" and abs(meta["seconds"]-c["duration"]) > 1/24:
                        issues.append("预演时长与镜头不符")
                    entry.update(size=size,fps=meta["fps"],seconds=meta["seconds"],
                                 status="待复核" if issues else "已测量",issues=issues)
                    if issues:
                        warnings.append(c["id"]+" 参考视频需核对："+"、".join(issues))
                except (ValueError, CalledProcessError, OSError, KeyError):
                    warnings.append(c["id"]+" 视频参考未能解码")
    checks = dict(input_video=media,seconds=length, durations=[c["duration"] for c in clips], ratio=ratio,
                  api_native=SIZES[ratio], delivery_target=safe["canvas"], fps=24,
                  captions=safe, missing=missing, channel="Super Muse", warnings=warnings, platform=p["platform"], route=p["route"],
                  visual_review=["静音首帧、3 秒钩子、10 秒冲突、结尾追更动机", "逐句回看说话人、齿唇闭合、旁听者闭口",
                    "定妆对照脸型、发际线、衣饰左右、手指和肢体、照明及破坏状态",
                    "逐帧检查切点和乱码，平台真机核实字幕遮挡及披露；未自动判定"],
                  reshoot=[dict(clip=c["id"], verify=c["clip"].get("check"), action="先修失败拍并比较前后接帧，保留已通过版本") for c in clips])
    checks["clip_notes"] = review["notes"]
    checks["review_file"] = "continuity.json"
    checks["resolution_note"] = "API 规格与交付目标分列。原片、预演与成片均须单独实测。"
    checks["review_windows"] = [dict(start=t, end=min(length,t+span), clips=list(dict.fromkeys(
        b["clip"] for b in review["beats"] if b["start"] < t+span and b["end"] > t)))
        for t, span in [(0,3),(0,10),(max(length-5,0),5)]]
    files = {"continuity.json":review, "quality.json":checks, "publish.json":pub, "dialogue.json":rows}
    adaptation_data = None
    if p["route"] == "A":
        files["remake.json"] = plan_remake(p, clips)
        if p["remake"]["rights"]=="pending":
            warnings.append("片源状态待核实，当前仅出离线稿")
        if p["remake"].get("policy") == "one-to-one":
            import adaptation
            adaptation_data = adaptation.check(plan,clips,path.parent)
            checks["production_state"] = "待开拍"
            checks["adaptation"] = "改编.json"
            checks["story_review"] = "请对照原片核实实际语义和表演，编号只证明覆盖关系"
            if abs(adaptation_data["delta"]) > max(3,.1*adaptation_data["source_seconds"]):
                warnings.append("本集时长变化超过排练提醒值，核对语速和动作留白，保留原集尾")
    from case_direction import report as case_report
    cases=case_report(clips)
    if cases:
        checks["casebook"]=dict(file="cases.json",applied=cases["applied"],seams=cases["seams"])
    if p.get("storyboards")=="auto":
        checks["storyboards"]={"file":"stills.json","previs":[c["id"] for c in clips if c["mode"]=="previs"]}
    checks["take_review"]={"status":"待复核","script":"take34.py","note":"先检查实拍逐拍样本和原声，再绑定已复核尾帧"}
    if adaptation_data:
        checks["shot_map"]="shot-map.json"
    director.export(plan, clips, path.parent, out, assets)
    if adaptation_data:
        adaptation.export(plan,clips,out,adaptation_data,path.parent)
    for name, text in rehearsal(clips).items():
        (out/name).write_text(text, encoding="utf-8")
    for name, data in files.items():
        (out/name).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    for ext, data in [("srt", srt), ("ass", ass)]:
        (out/("English."+ext)).write_text(data, encoding="utf-8-sig")
    script = "\n\n".join(f"**{r['start']:g}–{r['end']:g}s · {r['speaker']}**  \n{r['line']}  \n{r['zh']}" for r in rows)
    (out/"对白.md").write_text(script, encoding="utf-8")
    board = out/"分镜.html"
    html = board.read_text(encoding="utf-8")
    nav = "　".join(f'<a href="{url}">{label}</a>' for url,label in
                    [("English.ass","英文字幕"),("对白.md","双语稿"),
                     ("听读.md","听读稿"),("静音.md","静音稿"),("continuity.json","逐拍复核"),("publish.json","发行草稿"),("quality.json","质检单")])
    if cases:
        nav += '　<a href="导演案例.md">导演案例</a>　<a href="cases.json">匹配依据</a>'
    if adaptation_data:
        nav = '<a href="逐场对照.html">原片与改编 · 待开拍</a>　<a href="逐镜对照.html">逐镜检视</a>　'+nav
    block = (f'<body data-ratio="{ratio}"><nav>{nav}</nav><header>')
    html = html.replace("<header>",block,1).replace("</h1>", "</h1><p>"+
             escape(" · ".join([p["market"],plan["locale"],p["genre"]]))+"</p>",1)
    if review["drama"]:
        d = review["drama"]
        outline = "".join(f'<p><strong>{label}</strong>　{escape(d[key])}</p>'
                          for key,label in (("setting","地区"),("desire","诉求"),("cost","代价"),("change","转变")))
        beats = "　".join(f"""<a href="#clip-{t['clip']}">{t['time']:g}s · {escape(t['event'])}</a>"""
                         for t in review["turns"])
        seeds = "".join(f'<p>第 {x["setup"]} → {x["payoff"]} 集　{escape(x["evidence"])}</p>' for x in d["seeds"])
        html = html.replace("</header>", "</header><details class='ledger' open><summary>人物选择与伏笔</summary>"
                            +outline+beats+seeds+"</details>",1)
    notes = list(warnings)
    if missing:
        notes.append("待制作或绑定素材：" + "、".join(missing))
    if notes:
        html = html.replace("</nav>", "</nav><aside class='pending'>" + "<br>".join(map(escape,notes)) + "</aside>",1)
    board.write_text(html, encoding="utf-8")
    return dict(out=str(out), seconds=length, clips=len(clips), lines=len(rows), warnings=warnings)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.episode.resolve(), args.out, args.baseline), ensure_ascii=False))
    except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
        parser.error(str(exc))
