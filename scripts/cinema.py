"""为英文新拍镜头编译电影首帧。无模型调用，不导入三维渲染器。"""
import json
from pathlib import Path
import re

from en_prompt import assert_english, english, modern
from fieldspec import require, names, words, lookup, load_plan


def frame_recipe(plan, clip, beat, current):
    actors = clip.get("wardrobe", {})
    require(isinstance(actors, dict), "wardrobe 需要对象")
    assets = plan["assets"]
    declared = names(clip.get("refs", []), "refs")
    visible = names(beat.get("visible_refs", declared), "visible_refs")
    require(set(visible) <= set(declared), "visible_refs 只能选择本段 refs")
    pictured = []
    for key in visible:
        ref = lookup(assets, key, {"character","face","style","prop","place"}, "首帧")
        if beat.get("offscreen") and key == beat.get("speaker"):
            continue
        if ref["role"] == "character" and key in actors:
            key = actors[key]
            lookup(assets, key, {"character"}, "换装")
        pictured.append(key)
    if modern(plan):
        require("still" in beat, f"{clip['id']} 自动首帧需独立的 still，写动作前的静态构图，或绑定已有 frame")
    pose = words(beat.get("still",beat.get("shot")), "首帧构图")
    craft = beat.get("craft", {})
    framing = beat.get("opening_camera") or beat.get("camera") or craft.get("move",{}).get("start","")
    instructions = [
        "Create a single full-bleed cinematic still at the opening instant of the shot.",
        "No panel grid, captions, labels or visible typography.",
        "Keep screen direction, light sources and the established scale of the room consistent.",
        ("Opening composition: " if "still" in beat else
         "Freeze the starting pose of this action before its result is visible: ") + pose,
        framing, craft.get("lens",""), beat.get("depth",""),
    ]
    if modern(plan):
        # 视频运镜和结果不应进入图片。景深、光线、初始焦点可显式给出。
        instructions = ["Single full-bleed film still, before movement. No captions or panels.",
                        pose, beat.get("opening_camera"), craft.get("lens"), beat.get("depth")]
    for key, state in beat.get("focus",{}).items():
        require(key in current and current[key]==state, f"{clip['id']} {key} 首帧版本与当前状态不一致")
        track=plan["states"][key]
        variant=track["variants"][state]
        instructions.extend([track.get("anchor"),variant.get("hold",variant["text"])])
        if "parts" in track:
            from locks import describe
            subset=beat.get("show_parts",{}).get(key)
            instructions.append(describe(track,state,declared,subset))
        if variant.get("ref"):
            pictured.append(variant["ref"])
    purpose = {}
    for key in dict.fromkeys(pictured):
        item = assets[key]
        desc = item.get("desc","")
        if item.get("path"):
            purpose[key] = desc or "Preserve the visible design, proportions and distinguishing details."
        elif desc:
            instructions.append(f"{key}: {desc}" if modern(plan) else f"{key}. {desc}")
    if beat.get("offscreen"):
        instructions.append("Keep the off-camera speaker outside the frame.")
    text=assert_english(" ".join(words(x,"电影首帧") for x in instructions if x),"电影首帧")
    return {"role":"frame","draw":text,"ratio":plan["ratio"],"from":list(purpose),"purpose":purpose}


def expand(plan, root, initial):
    prod=plan.get("production",{})
    mode=prod.get("storyboards","manual")
    require(mode in ("auto","manual"),"storyboards 选择 auto 或 manual")
    if mode=="manual":
        return
    require(english(plan),"自动电影分镜需英文项目")
    assets=plan.setdefault("assets",{})
    folder=Path("media")
    remake=prod.get("remake",{})
    if isinstance(remake,dict) and remake.get("policy")=="one-to-one":
        from adaptation import inside, identifier
        pack=load_plan(inside(root,remake["record"]))
        folder/=identifier(pack["series"])
    folder/="stills"
    require((root/folder).resolve().is_relative_to(root.resolve()),"首帧素材目录越界")
    current=dict(initial)
    pending=[]
    reserved={str((root/item["path"]).resolve()).casefold() for item in assets.values() if item.get("path")}
    for clip in plan["clips"]:
        cid=words(clip.get("id"),"片段 id")
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,55}",cid),"片段编号无效")
        for index,beat in enumerate(clip.get("beats",[]),1):
            require(isinstance(beat,dict),"拍需要对象")
            if "still" in beat:
                assert_english(words(beat["still"],"still"),"still")
            if "visible_refs" in beat:
                require(set(names(beat["visible_refs"],"visible_refs"))<=set(clip.get("refs",[])),
                        "visible_refs 只能选择本段 refs")
            continue_frame=index==1 and clip.get("join")=="action"
            if (not continue_frame and clip.get("mode","new")=="new" and (index==1 or (beat.get("cut") and (not modern(plan) or beat.get("still"))))
                    and "frame" not in beat):
                name=f"Still_{cid}_{index:02d}"
                path=folder/(name+".png")
                key=str((root/path).resolve()).casefold()
                require(name not in assets and key not in reserved, "首帧编号或路径冲突 "+name)
                reserved.add(key)
                spec=frame_recipe(plan,clip,beat,current)
                spec["path"]=path.as_posix()
                pending.append((beat,name,spec))
            delta=beat.get("changes",{})
            require(isinstance(delta,dict),"changes 应为对象")
            current.update(delta)
    for beat,name,spec in pending:
        assets[name]=spec
        beat["frame"]=name


def report(plan, clips, images, folder, root):
    from board import link
    from html import escape as h
    entries=[]
    for c in clips:
        for i,b in enumerate(c["clip"]["beats"],1):
            if "frame" not in b:
                continue
            key=b["frame"]
            asset=plan["assets"][key]
            spec=images.get(key,{})
            path=(root/asset["path"]).resolve()
            entries.append(dict(clip=c["id"],beat=i,name=key,at=c["times"][i-1][0],
                           request=spec.get("request_file"),dependencies=asset.get("from",[]),
                           still=b.get("still",b["shot"]),image=link(path,folder) if path and path.is_file() else None))
    result=dict(version="3.5",route="stills",frames=entries,
                previs=[c["id"] for c in clips if c["mode"]=="previs"],
                steps=["原片拆镜","英文改编","本剧定妆与环境","电影分镜首帧","图生视频","质检与精剪"])
    (folder/"stills.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    html=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
          '<title>电影分镜 · 首帧审看</title><style>body{max-width:1000px;margin:auto;padding:4vw;color:#142b34;background:#faf9f4;font:16px/1.65 system-ui;overflow-wrap:anywhere}a{color:#00655a}h1,h2{line-height:1.25}small{font-weight:650;color:#a53923}section{border-top:1px solid #bbcac5;padding:20px 0}img{max-width:100%;max-height:540px}summary{cursor:pointer;color:#00655a}p{margin:.6em 0}</style>',
          '<a href="分镜.html">逐拍分镜</a>　<a href="stills.json">附件清单</a><h1>'+h(plan["title"])+'</h1>',
          '<p>先审本剧人物定妆、空间和道具，再逐镜核对首帧。检查目线、持物手、服装和光向。图像未制作时下方展示英文指令。图片就绪后重新编译即可审看。</p>']
    rehearsal=folder/"排练单.md"
    if rehearsal.is_file():
        html.append('<details><summary>开拍前排练 · 接片、声样、对白余量与保留音效</summary><pre style="white-space:pre-wrap">'+h(rehearsal.read_text(encoding="utf8"))+'</pre></details>')
    base=[(name,spec) for name,spec in images.items() if plan["assets"][name]["role"]!="frame" and spec.get("request_file")]
    if base:
        html.append('<section><small>第一步　/　定妆与场景</small><h2>本剧视觉参考</h2>')
        roles={"character":"人物","face":"面部","prop":"道具","place":"场景","style":"风格"}
        for asset,spec in base:
            role=roles.get(plan["assets"][asset]["role"],"参考")
            deps=" → ".join(plan["assets"][asset].get("from",[]))
            tag="　依据 "+h(deps) if deps else ""
            html.append(f'<div>{role}　<a href="{h(spec["request_file"])}">{h(asset)} · 图片指令</a>{tag}</div>')
        html.append('</section>')
    html.append(f'<section><small>第二步　/　逐镜审看</small><h2>{len(entries)} 张电影关键帧</h2><p>首帧确认后，再进入各段图生视频。每段出现多个机位时，在相应切点使用对应图片。</p></section>')
    for r in entries:
        key=r["name"]
        html.append(f'<section><small>{h(r["clip"])}　/　第 {r["beat"]} 拍　·　段内 {r["at"]:g} 秒</small><h2>{h(key)}</h2>')
        if r["image"]:
            html.append(f'<a href="{h(r["image"])}"><img alt="{h(key)}" src="{h(r["image"])}"></a><p>已找到图片，待审看</p>')
        else:
            html.append('<small>待制作或绑定</small>')
        html.append(f'<p lang="en">{h(r["still"])}</p><p>参考顺序　{h(" → ".join(r["dependencies"]) or "无额外参考")}</p>')
        if r["request"]:
            html.append(f'<details><summary>查看完整英文首帧指令</summary><p lang="en">{h(images[key]["request"]).replace(chr(10),"<br>")}</p></details>')
            html.append(f'<a href="{h(r["request"])}">图片请求</a>　')
        html.append(f'<a href="{r["clip"]}.muse.txt">对应视频请求</a></section>')
    (folder/"电影分镜.html").write_text("\n".join(html)+"</html>",encoding="utf8")
    return result
