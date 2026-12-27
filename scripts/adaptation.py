"""从独立原剧记录核对一集对一集的改编。仅在本地制作提示词、镜表和证据页。"""
import json
from html import escape
import math
from pathlib import Path
import re

from fieldspec import load_plan, words, require, names, local_path
from ledger import fingerprint, file_hash
from speech import estimate


def inside(root, value):
    file=(root/local_path(value,"项目文件")).resolve()
    require(file.is_relative_to(root.resolve()), "请复制到本剧独立目录，禁止引用目录外素材")
    return file


def identifier(value):
    require(re.fullmatch(r"[a-zA-Z0-9_-]{1,50}",words(value,"编号")), "编号需用英文、数字、横线或下划线")
    return value


def lock_record(plan,root):
    p=plan["production"]
    m=p.get("remake",{})
    require(plan.get("locale","").startswith("en-"),"按集转绘请指定英文地区")
    require(p.get("route")=="A" and m.get("policy")=="one-to-one","按集转绘只走 A 线")
    pack=load_plan(inside(root,m["record"]))
    require(fingerprint(pack)==m["record_hash"],"原剧记录已改变，重新复核对应关系")
    require(type(m["episode"]) is int and m["episode"]>0 and
            m["episode"]==pack["episode"]==p["episode"],"原剧和改编集号不一致")
    require(pack["source"]==m["source"] and pack["seconds"]==m["source_seconds"],"原片名或时长不符")
    identifier(pack["series"])
    require(type(p.get("episodes")) is int and type(p.get("episode")) is int and p["episodes"]>=p["episode"],"季集数不能小于集号")
    require(Path(pack["source"]).name==pack["source"],"片源只填本集文件名")
    require(type(pack["episode"]) is int, "集号应是整数")
    if "evidence" in pack:
        data=load_plan(inside(root,pack["evidence"]))
        local_video=inside(root,pack["source"])
        if local_video.exists():
            require(local_video.is_file() and file_hash(local_video)==pack["sha256"],"本地原片已换版，需要重新拆片")
        require(data["format"]=="source-1" and data["episode"]==m["episode"] and
                data["sha256"]==pack["sha256"] and data["name"]==pack["source"] and
                abs(data["seconds"]-pack["seconds"])<.001 and fingerprint(data)==pack["evidence_hash"],
                "拆片记录与本集不符")
    else:
        require(pack.get("type")=="script","视频工程缺少拆片记录")
        data={"cues":pack["cues"]}
    library=(root.resolve()/"media"/pack["series"])
    require(library.resolve()==library,"素材目录不允许链接到其他工程")
    for label,asset in plan["assets"].items():
        if asset.get("path"):
            path=inside(root,asset["path"])
            require(path.is_relative_to(library),
                    f"{label} 只能引用本剧 media/{pack['series']} 目录")
    return pack,data


def check(plan, clips, root):
    p=plan["production"]
    pack,data=lock_record(plan,root)
    m=p["remake"]
    cast=pack["cast"]
    require(isinstance(cast,dict) and cast,"缺原角色映射")
    require(len(set(cast.values()))==len(cast),"不能把不同原角色合并到同一角色")
    for name,key in cast.items():
        words(name,"姓名")
        require(key in plan["assets"] and plan["assets"][key]["role"]=="character",f"缺少角色 {key}")
    for key in ("setting","relationship","stakes","evidence","language"):
        words(m["locale_diff"].get(key),key)
    scenes,events={},{}
    expected=[]
    cursor=0
    for scene in pack["scenes"]:
        sid=identifier(scene["id"])
        require(sid not in scenes and scene["events"],"原场次重复或无关键事件")
        require(abs(scene["in"]-cursor)<.001 and scene["out"]>cursor,"原场次时间有缺漏、重叠或倒序")
        cursor=scene["out"]
        words(scene["purpose"],sid)
        scenes[sid]=scene
        last=scene["in"]
        for event in scene["events"]:
            code=identifier(event["id"])
            require(code not in events and last<=event["at"]<cursor,"事件重复、时间越界或倒序")
            last=event["at"]
            words(event["fact"],code)
            require(event["kind"] in ("action","reveal","reversal","ending"),"原片事件类型无效")
            events[code]=(sid,event)
            expected.append(code)
    require(expected and abs(cursor-pack["seconds"])<.001,"原片结尾未覆盖")
    require([e for e in expected if events[e][1]["kind"]=="ending"]==[expected[-1]],"只允许一个原集尾，必须最后出现")
    cues={x["id"]:x for x in data["cues"]}
    require(len(cues)==len(data["cues"]) and list(cues)==list(range(1,len(cues)+1)),"原字幕编号错误")
    skipped=pack.get("excluded",{})
    require(isinstance(skipped,dict),"排除清单须按字幕编号登记")
    for key,reason in skipped.items():
        require(key in {str(i) for i in cues},"排除的字幕编号无效")
        words(reason,"非对白说明")
    used,actual,rows=[],[],[]
    speakers=pack.get("speakers",{})
    require(isinstance(speakers,dict), "原片角色表格式不符")
    require(not set(skipped).intersection(speakers),"已标注说话人的字幕不能作为非对白排除")
    require(all(str(n) in speakers and speakers[str(n)] in cast for n in cues if str(n) not in skipped),
            "存在没有对应角色的原片台词")
    offset=cursor=0
    require(len(m["segments"])==len(clips),"转绘片段数不符")
    for c,seg in zip(clips,m["segments"]):
        sid=seg["scene"]
        require(sid in scenes and seg["clip"]==c["id"],"原场次或片段引用错误")
        sc=scenes[sid]
        start,end=seg["in"],seg["out"]
        require(all(type(x) in (int,float) and math.isfinite(x) for x in (start,end)) and
                abs(start-cursor)<.001 and sc["in"]<=start<end<=sc["out"],"片段源时间必须按场连续，不能漏场、跨场或重排")
        cursor=end
        require(not c["clip"].get("copy_audio"),"英文改编不能复制原片对白")
        for i,(beat,(l,r)) in enumerate(zip(c["clip"]["beats"],c["times"]),1):
            at=f"{c['id']} 第{i}拍"
            ids=names(beat.get("preserves",[]),at)
            for eid in ids:
                require(eid in events and events[eid][0]==sid and start<=events[eid][1]["at"]<end,
                        at+" 原事件与源区间不符")
            actual.extend(ids)
            origins=beat.get("cue_ids",[])
            require(isinstance(origins,list) and all(type(n) is int and n in cues for n in origins),at+" 字幕编号无效")
            if "line_reason" in beat:
                words(beat["line_reason"],at+" 改写说明")
            if "line" in beat:
                words(beat.get("zh"),at+" 缺中文对译")
                require(beat["speaker"] in cast.values(),at+" 缺原角色")
                require(origins or words(beat.get("line_reason"),at+" 新增对白须记录来源"),at)
                for n in origins:
                    q=cues[n]
                    require(q["start"]<end and start<q["end"],at+" 原字幕与源区间不相交")
                    speaker=speakers.get(str(n))
                    require(cast.get(speaker)==beat["speaker"],at+" 原角色与英文说话人不一致")
                used.extend(origins)
            else:
                require(not origins,at+" 无台词拍不能绑定原对白")
            rows.append(dict(scene=sid,clip=c["id"],beat=i,start=offset+l,end=offset+r,
                             source_start=start,source_end=end,purpose=sc["purpose"],events=[events[e][1] for e in ids],
                             original=[cues[n] for n in origins],speaker=beat.get("speaker"),
                             shot=beat["shot"],line=beat.get("line"),zh=beat.get("zh"),
                             cue_note=beat.get("line_reason"),estimated=estimate(beat)["seconds"] if "line" in beat else 0))
        offset+=c["duration"]
    require(abs(cursor-pack["seconds"])<.001,"原片时间轴未覆盖")
    require(actual==expected,"关键动作、反转或结局有遗漏、重复或顺序变化")
    require(rows[-1]["events"] and rows[-1]["events"][-1]["id"]==expected[-1],"原悬念必须落在最后一拍")
    require(used==[n for n in cues if str(n) not in skipped],"原字幕有遗漏、重用或调序")
    require(offset==p["seconds"],"目标时长不符")
    from remake import plan_remake
    plan_remake(p, clips)
    return dict(episode=p["episode"],series=pack["series"],source=pack["source"],source_seconds=cursor,
                seconds=offset,delta=round(offset-cursor,3),cast=cast,changes=m["locale_diff"],
                source_ending=events[expected[-1]][1]["fact"],target_ending=p["cliffhanger"],
                source_scenes=len(scenes),events=len(expected),cues=len(used),excluded=skipped,rows=rows,
                submitted=False,status="待开拍",review="程序校验引用与顺序，导演逐场复核动作和含义")


def export(plan, clips, out, data, root):
    from board import link
    pack,source = lock_record(plan,root)
    evidence_dir=inside(root,pack["evidence"]).parent if "evidence" in pack else None
    import shotmap34
    shotmap34.export(data,source,clips,out,evidence_dir)
    manifest=load_plan(out/"manifest.json")
    jobs=[]
    seen=set()
    def visit(name):
        if name in seen:
            return
        seen.add(name)
        asset=plan["assets"][name]
        for parent in asset.get("from",[]):
            visit(parent)
        if name in manifest["images"]:
            item=manifest["images"][name]
            jobs.append(dict(name=name,role=asset["role"],request=item["request_file"],
                             refs=asset.get("from",[]),status="已找到，待复核" if Path(item["path"]).is_file() else "待制作"))
    for name in plan["assets"]:
        visit(name)
    for c in clips:
        jobs.append(dict(name=c["id"],role="video",request=c["id"]+".muse.txt",
                         refs=[f["name"] for f in c["files"]],status="待开拍"))
    data["jobs"]=jobs
    (out/"改编.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
    page=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
          '<title>原剧与欧美版对照</title><style>body{max-width:1060px;margin:auto;padding:4vw;color:#172f37;background:#fcfaf4;font:16px/1.7 system-ui;overflow-wrap:anywhere}section{border-top:1px solid #bcc8c8;padding:12px 0}h1,h2{line-height:1.25}a,b{color:#864222}.pair{display:grid;gap:24px;grid-template-columns:1fr 1fr}small{color:#506063}button{font:inherit;padding:6px 11px;border:1px solid #afc5bc;border-radius:6px;background:#f3f8f5;color:#185e51;cursor:pointer}button:hover{background:#d9eadf}button:focus-visible,a:focus-visible{outline:3px solid #ad4b29}#screen button{margin:6px}summary{cursor:pointer}li{margin:.5em}strong{color:#185e51}@media(max-width:650px){.pair{grid-template-columns:1fr;gap:4px}}</style>',
          '<a href="分镜.html">英文分镜</a>　<a href="逐镜对照.html">逐镜检视</a>　<a href="#jobs">定妆与生成顺序</a>　<a href="改编.json">完整对照数据</a>',
          f'<h1>{escape(plan["title"])} · 第 {data["episode"]} 集</h1>',
          f'<strong>待开拍 · 未提交</strong>　原片 {data["source_seconds"]:g} 秒 → 英文排练 {data["seconds"]:g} 秒',
          f'<p>{data["source_scenes"]} 场 · {data["events"]} 个关键事件 · {data["cues"]} 条原对白。{data["review"]}。</p>',
          '<p>'+escape("　/　".join(f"{k} → {v}" for k,v in data["cast"].items()))+'</p>']
    page.extend(f'<p>{escape(t)}</p>' for t in data["changes"].values() if isinstance(t,str))
    if (root/"选片对照.md").is_file():
        page.insert(3,f'<p><a href="{escape(link(root/"选片对照.md",out))}">选片评估</a></p>')
    if evidence_dir and (evidence_dir/"原片拆解.html").is_file():
        page.insert(3, f'<p><a href="{escape(link(evidence_dir/"原片拆解.html",out))}">查看原片切点与抽帧</a></p>')
    local_video = root/pack["source"]
    local_src = link(local_video,out) if evidence_dir and local_video.is_file() else ""
    is_script=pack.get("type")=="script" and not evidence_dir
    if is_script:
        page=[line.replace("原片 ","原稿 ") for line in page]
        page.append('<p>原稿为文字剧本，以下按剧本时间逐拍对照。</p>')
    else:
        page.append("""<details open><summary>对照本地原片</summary>
    <p>点原片时间回看该区间。未随包携带原片时，请选取本地视频，不会上传。</p>
    <input type="file" id="file" accept="video/*" style="max-width:100%">
    <span id="status" role="status"></span></details>
    <div id="screen" hidden style="position:sticky;top:0;background:#162e34;z-index:2;text-align:center">
    <video controls playsinline style="display:block;margin:auto;max-width:100%;max-height:32vh"></video>
    <button type="button" id="hide">收起播放器</button></div>""")
    last=None
    for r in data["rows"]:
        if last!=r["scene"]:
            last=r["scene"]
            page.append(f'<h2>{escape(last)}　{escape(r["purpose"])}</h2>')
        if evidence_dir:
            candidates=[shot for shot in source["shots"]
                        if any(shot["in"]<=e["at"]<shot["out"] for e in r["events"])
                        or any(shot["in"]<q["end"] and q["start"]<shot["out"] for q in r["original"])]
            if candidates:
                r=dict(r,source_start=max(r["source_start"],candidates[0]["in"]),
                         source_end=min(r["source_end"],candidates[-1]["out"]))
        if is_script:
            page.append(f'<section class="pair"><div><b>原稿 {r["source_start"]:g}–{r["source_end"]:g}s</b>')
        else:
            page.append(f'<section class="pair"><div><button type="button" data-from="{r["source_start"]}" data-end="{r["source_end"]}">▶ 原片 {r["source_start"]:g}–{r["source_end"]:g}s</button>')
        for event in r["events"]:
            if evidence_dir:
                shots=[shot for shot in source["shots"] if shot["in"]<=event["at"]<shot["out"]]
                if shots and shots[0].get("frames"):
                    shot=shots[0]
                    frame=min(shot["frames"],key=lambda x:abs(x["time"]-event["at"]))
                    img=inside(evidence_dir,frame["image"])
                    if img.is_file() and img.suffix.lower() in (".jpg",".png"):
                        src=escape(link(img,out))
                        page.append(f'<figure style="margin:12px 0"><a href="{src}"><img src="{src}" style="max-height:215px;max-width:100%" loading="lazy" alt="原片抽帧"></a><figcaption>取样 {frame["time"]:.2f}s</figcaption></figure>')
            page.append(f'<p><b>{event["at"]:g}s</b>　{escape(event["fact"])}</p>')
        if r["cue_note"]:
            page.append(f'<p>改写说明　{escape(r["cue_note"])}</p>')
        for cue in r["original"]:
            page.append(f'<div>#{cue["id"]}　{escape(cue["text"])}</div>')
        page.append(f'</div><div><a href="分镜.html#clip-{r["clip"]}">{r["clip"]} · 第 {r["beat"]} 拍</a>　{r["start"]:g}–{r["end"]:g}s<p>{escape(r["shot"])}</p>')
        if r["line"]:
            page.append(f'<p><small>预计说话 {r["estimated"]:.1f} 秒，分配 {r["end"]-r["start"]:g} 秒</small></p>')
            page.append(f'<strong>{escape(r["speaker"])}　{escape(r["line"])}</strong><div>{escape(r["zh"])}</div>')
        page.append('</div></section>')
    page.append(f'<h2>集尾核对</h2><p>{escape(data["source_ending"])}</p><p>{escape(data["target_ending"])}</p>')
    if data["excluded"]:
        page.append("<h2>未进入对白的原字幕</h2>")
        for key,reason in data["excluded"].items():
            page.append(f'<p>#{escape(key)}　{escape(source["cues"][int(key)-1]["text"])}　{escape(reason)}</p>')
    page.append('<h2 id="jobs">定妆与生成顺序</h2><p>点名称查看英文请求。附件列按实际送模顺序列出。当前只交付指令，附件准备好后再核对。</p><ol>')
    for job in jobs:
        page.append(f'<li><a href="{job["request"]}">{escape(job["name"])}</a> · {job["status"]}　{escape(" → ".join(job["refs"]))}</li>')
    page.append("</ol>")
    if is_script:
        page.append("</html>")
        (out/"逐场对照.html").write_text("\n".join(page),encoding="utf8")
        return
    page.append(f'<script>const duration={float(data["source_seconds"])};const localSrc={json.dumps(local_src)};')
    page.append("""const pick=document.querySelector('#file'),v=document.querySelector('video'),screenBox=document.querySelector('#screen'),msg=document.querySelector('#status')
    let url,stopAt=null,nextRange=null
    if(localSrc){url=localSrc;v.src=localSrc;v.preload="metadata"}
    pick.onchange=()=>{
      const f=pick.files[0]
      if(!f)return
      v.pause()
      if(url && url.startsWith('blob:'))URL.revokeObjectURL(url)
      stopAt=null
      v.src=url=URL.createObjectURL(f)
      msg.textContent="正在读取"
    }
    v.onloadedmetadata=()=>{
      msg.textContent=Math.abs(v.duration-duration)>.25?"时长不符，请核对版本":"已读取，请核对片名和集号"
      if(nextRange){const b=nextRange;nextRange=null;b.click()}
    }
    v.onerror=()=>{url=null;msg.textContent="文件无法播放，请换用兼容编码"}
    let tick=0
    function clampPreview(){
      if(stopAt!==null && v.currentTime>=stopAt){
        const end=stopAt
        stopAt=null
        v.pause()
        v.currentTime=Math.max(0,end-.001)
      }
    }
    function watchPreview(){
      clampPreview()
      if(!v.paused && stopAt!==null)tick=requestAnimationFrame(watchPreview)
    }
    v.ontimeupdate=clampPreview
    v.onplaying=()=>{cancelAnimationFrame(tick);watchPreview()}
    v.onpause=()=>cancelAnimationFrame(tick)
    document.querySelector('#hide').onclick=()=>{v.pause();screenBox.hidden=true}
    for(const b of document.querySelectorAll('button[data-from]'))b.onclick=async()=>{
      if(!url){nextRange=b;pick.click();return}
      screenBox.hidden=false
      stopAt=Number(b.dataset.end)
      v.currentTime=Number(b.dataset.from)
      cancelAnimationFrame(tick);watchPreview()
      try{await v.play()}catch{msg.textContent="请使用播放器的播放按钮"}
    }
    </script></html>""")
    (out/"逐场对照.html").write_text("\n".join(page),encoding="utf8")

