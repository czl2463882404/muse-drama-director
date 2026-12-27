"""为已编排的英文片段选择导演手法。只在现有拍内补充调度。"""
import json
import re
from html import escape

from casebook import LABELS, methods, tags, search, library, url
from fieldspec import require, fields, names
from en_prompt import assert_english
from speech import estimate


def options(plan, clip):
    prod=plan.get("production",{})
    mode="auto" if prod.get("route") in ("A","B") else "off"
    config=dict(mode=mode,prefer=[],exclude=[],sampled_only=False)
    for source in (prod,clip):
        if "casebook" not in source:
            continue
        obj=source["casebook"]
        if isinstance(obj,str):
            obj=dict(mode=obj)
        fields(obj,"mode prefer exclude sampled_only","casebook")
        config.update(obj)
    require(config["mode"] in ("off","suggest","auto"),"casebook.mode 选 off、suggest 或 auto")
    require(type(config["sampled_only"]) is bool,"sampled_only 使用布尔值")
    for key in ("prefer","exclude"):
        for item in names(config[key],"casebook."+key):
            require(item in methods(),"未知精选案例 "+item)
    require(not set(config["prefer"]).intersection(config["exclude"]),"案例不能同时优先和排除")
    return config


def signals(plan,clip):
    beats=clip["beats"]
    per=[]
    for b in beats:
        craft=b.get("craft",{})
        text=" ".join([b.get("shot",""),b.get("camera",""),b.get("line",""),
                       craft.get("action",""),craft.get("listen",""),craft.get("turn","")])
        hit=tags(text)
        if "line" in b:
            hit.add("dialogue")
        if b.get("offscreen") or b.get("voice"):
            hit.add("voices")
        if craft.get("turn") in ("reversal","reveal"):
            hit.add("reveal")
        if b.get("focus") or b.get("changes"):
            hit.add("state")
        per.append(hit)
    context=tags(" ".join([clip.get("goal",""),clip.get("scene","")]))
    if any(plan["assets"][k]["role"]=="prop" for k in clip.get("refs",[])):
        context.add("prop")
    if clip.get("mode")=="continue":
        context.add("continuation")
    return per,context


def rank(plan,clip,times,config):
    per,context=signals(plan,clip)
    beats=clip["beats"]
    all_hits=set.union(context,*per)
    speakers={b["speaker"] for b in beats if "line" in b}
    turns=[i for i,b in enumerate(beats) if "line" in b]
    pairs={i for j,i in zip(turns,turns[1:]) if beats[i]["speaker"]!=beats[j]["speaker"]}
    actors=[k for k in clip.get("refs",[]) if plan["assets"][k]["role"] in ("character","face")]
    actions=[tags(b["shot"]) for b in beats]
    spare=[right-left-(estimate(b)["seconds"] if "line" in b else 0)
           for b,(left,right) in zip(beats,times)]
    candidates=[]
    for key,card in methods().items():
        if key in config["exclude"] or config["sampled_only"] and card["evidence"]!="sampled":
            continue
        kind=card["method"]
        pool=[]
        for i,(b,found) in enumerate(zip(beats,per)):
            line="line" in b
            face=line and not b.get("offscreen") and not re.search(
                r"back to (?:the )?camera|from behind|obscured|covered mouth|out of frame|silhouette|hands only|mouth hidden",
                b["shot"]+" "+b.get("camera",""),re.I)
            craft=b.get("craft",{})
            turn=craft.get("turn")
            focus=bool(b.get("focus") or b.get("changes"))
            silence=spare[i]
            # 先判断是否存在能执行该手法的拍。偏好和参考画幅都不能越过条件。
            visible=actions[i]
            # 镜头移动、被否定的动作不能当作真实换手。
            if re.search(r"\b(?:(?:camera|frame|view) (?:slides?|lifts?)|(?:not|never|doesn.t|don.t|without) (?:hand|pass|pick|slide|releas|lift|grip|hold|touch))",b["shot"],re.I):
                visible=visible-{"handoff","contact"}
            weight=0
            reason=""
            if kind=="pursuit" and "pursuit" in visible and len(actors)>=2:
                weight=13
                reason="两个角色在同一空间追逐"
            elif kind=="scale" and "scale" in visible and ("city" in all_hits or "fantasy" in all_hits):
                weight=12
                reason="巨物与环境需要统一尺度"
            elif kind=="identity" and b.get("cut") and len(actors)==1 and "identity" in all_hits and not b.get("changes"):
                weight=8
                reason="切镜后保持同一人物的固定特征"
            elif kind=="bridge" and i==0 and "continuation" in all_hits and "reaction" in visible and "closeup" in found:
                weight=11
                reason="近景延续已有反应"
            elif kind=="speech" and face and len(speakers)==1 and "closeup" in found:
                weight=8
                reason="单人可见近景对白"
            elif kind=="handoff" and "handoff" in visible and ("prop" in visible or (focus and "prop" in context)) and not re.search(
                    r"lifts? (?:his |her |their )?(?:eyes|brow|chin|head|gaze)",b["shot"],re.I):
                weight=10+3*bool(b.get("changes"))
                reason="物件移动或交接，需核对落稳状态"
            elif kind=="contact" and "contact" in visible and ((focus and "prop" in context) or "prop" in visible or "crowd" in visible) and not re.search(
                    r"holds? (?:her |his |their )?(?:gaze|eyes|breath|ground)|eye contact",b["shot"],re.I):
                weight=8+2*focus
                reason="接触点与持物侧需要同框可辨"
            elif kind=="negotiation" and "negotiation" in all_hits and i in pairs and face:
                weight=9+2*("negotiation" in found)
                reason="谈判双方轮流发言，存在条件或价码"
            elif kind=="dialogue" and i in pairs and face and (b.get("cut") or "reverse" in found):
                weight=7+("conflict" in all_hits)
                reason="换说话人并切反打，保持应答次序"
            elif kind=="reaction" and ("reveal" in found or turn in ("conflict","escalation")) and (face or ("reaction" in visible and not line)):
                weight=9+2*("reveal" in found)
                reason="冲突或信息揭露有可见的反应拍"
            elif kind=="closeup" and face and i==turns[-1] and ("closeup" in found or (
                    i>0 and not b.get("cut") and "closeup" in per[i-1])) and (
                    turn in ("cliff","payoff") or "monologue" in all_hits or "ending" in all_hits) and (
                    silence>=.45 or (i+1<len(beats) and "reaction" in per[i+1])):
                weight=14
                reason="末句近景有余量，保留一次自然反应"
            elif kind=="discovery" and ("discovery" in found or "reveal" in found) and "prop" in all_hits and (
                    "reaction" in found or "discovery" in found):
                weight=10
                reason="人物注意力与可见证据有关"
            elif kind=="voices" and len(speakers)>1 and line and "voices" in found:
                weight=9
                reason="多人对白含声样或画外音，需核对声源"
            elif kind=="task" and "task" in visible and face and not b.get("cut"):
                weight=8
                reason="劳动动作与对白共处一镜"
            if weight:
                if craft.get("action") or craft.get("listen"):
                    weight-=4
                matched=sorted(set(card["tags"]) & all_hits)
                score=weight+min(3,len(matched))+int(card["evidence"]=="sampled")
                if key in config["prefer"]:
                    score+=30
                pool.append((score,i,matched,reason))
        if not pool:
            continue
        score,i,matched,reason=max(pool,key=lambda row:row[0])
        candidates.append(dict(id=key,label=card["label"],method=kind,score=score,beat=i+1,
             signals=[LABELS[x] for x in matched],reason=reason,evidence=card["evidence"],
             scope=card["scope"],source=card["original"] or card["source"],
             guide=card["guide"],check=card["check"]))
    return sorted(candidates,key=lambda x:(-x["score"],x["id"])),all_hits


def cue_for(row,clip,plan):
    beat=clip["beats"][row["beat"]-1]
    role=beat.get("speaker","")
    cue=methods()[row["id"]]["cue"]
    if role and re.fullmatch("[A-Za-z][A-Za-z0-9_-]*",role):
        if row["method"]=="closeup":
            cue=f"Let {role}'s gaze settle before the last words. Leave a single natural reaction in the remaining time."
        elif row["method"]=="voices" and beat.get("offscreen"):
            cue=f"Keep {role}'s voice off camera. Let any visible listener respond with the eyes alone."
        elif row["method"]=="negotiation":
            cue=f"Give {role}'s reply its own cadence. Let the change in leverage come through the delivery."
        elif row["method"]=="reaction" and not beat.get("offscreen"):
            cue=f"Let {role}'s eyes register the change before the words, with no added dialogue."
    if row["method"]=="handoff":
        # 不擅自给单人拾取补上第二人接手，也不在起手后强制松开。
        cue="Keep the same object in view as the grip changes. Let its weight register in the supporting hand."
        if re.search(r"\b(?:hands? (?:over|her|him)|hands (?:the|a|an) .{1,45}? to|pass(?:es)? (?:it|the|a|her|him)|handoff|transfer)\b",beat["shot"],re.I):
            cue="Keep the same object visible through the handoff. Show which fingers take the weight before the other grip releases."
        elif re.search(r"\b(?:slides?|sliding|sets? down|puts? down|releases?)\b",beat["shot"],re.I):
            cue="Keep the same object in view. Preserve its markings and orientation as it moves."
    if row["method"] in ("handoff","contact"):
        props=[k for k in clip.get("refs",[]) if plan["assets"][k]["role"]=="prop"
               and re.search(r"\b"+re.escape(k)+r"\b",beat["shot"],re.I)]
        if len(props)==1 and re.fullmatch("[A-Za-z]+",props[0]):
            cue=cue.replace("the same object","the same "+props[0].lower())
    return assert_english(cue,"导演案例补充")


def direct(plan,clip,design,times):
    config=options(plan,clip)
    if config["mode"]=="off":
        return
    candidates,hit=rank(plan,clip,times,config)
    mode=clip.get("mode","new")
    blocked=mode in ("motion","edit","previs") or bool(clip.get("copy_audio"))
    why="无足够匹配证据，保留原分镜"
    chosen=candidates[0] if candidates else None
    applied=False
    cue=""
    if chosen:
        card=design["beats"][chosen["beat"]-1]
        cue=cue_for(chosen,clip,plan)
        craft=clip["beats"][chosen["beat"]-1].get("craft",{})
        locked=bool(craft.get("action") or craft.get("listen"))
        already=cue in card["prompt"] or cue in clip["beats"][chosen["beat"]-1]["shot"]
        if config["mode"]=="suggest":
            why="仅建议，保留原请求"
        elif blocked:
            why="已有视频调度或原声约束，仅供审阅"
        elif (chosen["method"] in ("handoff","contact","discovery") and
              re.search(r"out of (?:view|frame)|hidden|off[- ]screen|conceal|occluded|obscured|vanish|disappear",
                        " ".join(clip["beats"][chosen["beat"]-1].get(k,"") for k in ("shot","camera")),re.I)):
            why="原镜头指定遮挡或画外动作，仅供审阅"
        elif locked or already:
            why="本拍已有明确表演，保留导演设定"
        else:
            card["prompt"]=" ".join(filter(None,[card["prompt"],cue]))
            card["labels"].append(["导演手法",cue])
            applied=True
            why="已写入本拍英文请求"
    query=" ".join(sorted(hit & LABELS.keys()))
    # 仅用于导演翻查的外部索引，绝不把外部标题或提示词写入模型请求。
    related=[]
    if query and not config["sampled_only"]:
        for item in search(query,paired=True,limit=25):
            if item["id"] in methods():
                continue
            if not set(item["matched"]).intersection({"handoff","reaction","negotiation","reverse","task","combat","fantasy","reveal","dialogue","continuation","monologue","discovery"}):
                continue
            if len(item["matched"])<2:
                continue
            related.append({k:item[k] for k in ("id","title","url","ratio","matched","inspired")})
        related.sort(key=lambda r:(r["ratio"]!=plan["ratio"],r["inspired"],-len(r["matched"])))
        related=related[:3]
    design["casebook"]=dict(mode=config["mode"],ratio=plan["ratio"],signals=[LABELS[k] for k in sorted(hit & LABELS.keys())],
        selected=chosen,recommendations=candidates[1:3],related=related,applied=applied,
        cue=cue,status=why,unmatched_preferences=[k for k in config["prefer"] if k not in {r["id"] for r in candidates}])


def seam_notes(clips):
    result=[]
    for a,b in zip(clips,clips[1:]):
        left,right=a["clip"],b["clip"]
        if not all("casebook" in c["design"] for c in (a,b)):
            continue
        same=left.get("scene") and left.get("scene")==right.get("scene")
        match=left.get("end_frame") and left["end_frame"]==right["beats"][0].get("frame")
        if not (same or match or b["mode"]=="continue"):
            continue
        note=dict(left=a["id"],right=b["id"],checks=[])
        last,first=left["beats"][-1],right["beats"][0]
        if match:
            note["checks"].append("共用接点图 "+left["end_frame"]+"，复查动作没有重演")
        if "line" not in last and "line" not in first:
            span=a["times"][-1][1]-a["times"][-1][0]+b["times"][0][1]
            note["checks"].append(f"接点两侧连续 {span:g} 秒无台词，核对是否重复等待或刻意留白")
        elif last.get("pause") and first.get("pause") and (
                last.get("offscreen") or first.get("offscreen") or match):
            note["checks"].append("两侧都有停顿安排，听读时只保留一次必要的反应")
        shared=a["design"]["leave"].keys() & b["design"]["enter"].keys()
        if shared:
            note["checks"].append("入画时逐项对照持有者、朝向和数量："+"、".join(sorted(shared)))
        if note["checks"]:
            result.append(note)
    return result


def report(clips):
    matches=[dict(clip=c["id"],**c["design"]["casebook"]) for c in clips if "casebook" in c["design"]]
    if not matches:
        return None
    index=library()
    from ledger import fingerprint
    return dict(version="3.4",snapshot=index["updated"],sha256=index["sha256"],
                methods_sha256=fingerprint(methods()),
                applied=sum(x["applied"] for x in matches),matches=matches,seams=seam_notes(clips))


def panel(data):
    if not data:
        return ""
    row=data["selected"]
    status=escape(data["status"])
    if not row:
        return f'<p class="camera">案例检索　{status}</p>'
    link=url(row["source"])
    name=escape(row["label"])
    if link:
        name=f'<a href="{escape(link)}" target="_blank" rel="noopener noreferrer">{name} ↗</a>'
    return (f'<details class="ledger"><summary>导演案例 · {escape(row["label"])} · 第 {row["beat"]} 拍 · {status}</summary>'
            f'<p>{name}　{escape(row["scope"])}　{"已抽帧" if row["evidence"]=="sampled" else "仅读提示词"}</p>'
            f'<p>{escape(row["reason"])}。{escape(row["guide"])}</p>'
            f'<p>核对　{escape(row["check"])}</p><p lang="en">{escape(data["cue"])}</p></details>')


def export(folder,clips):
    data=report(clips)
    if not data:
        return
    (folder/"cases.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
    lines=["# 导演案例 · V3.4","",f'索引日期 {data["snapshot"]}　共 {len(data["matches"])} 段，{data["applied"]} 段采用英文调度。',"",
           "相似案例只供参考。案例情节、台词、视频和原演员均未导入。"]
    for m in data["matches"]:
        lines+=["",f'## {m["clip"]}　{m["status"]}',""]
        for r in ([m["selected"]] if m["selected"] else [])+m["recommendations"]:
            lines.append(f'- 第 {r["beat"]} 拍 · [{r["label"]}]({r["source"]}) · {r["scope"]} · {r["reason"]}。{r["check"]}')
        if m["cue"]:
            lines+=["","英文调度候选", "", m["cue"]]
        if m["related"]:
            lines+=["","索引候选（尚未审核，不进入请求）",""]
            for other in m["related"]:
                labels="、".join(LABELS[t] for t in other["matched"])
                lines.append(f'- {other["id"]}　{labels}　{other["ratio"] or "画幅待核"}')
        if m["unmatched_preferences"]:
            lines+=["","不符合本段条件的优先项　"+"、".join(m["unmatched_preferences"])]
    if data["seams"]:
        lines+=["","## 跨段复查",""]
        for item in data["seams"]:
            lines.append(f'- {item["left"]} → {item["right"]}　'+"。".join(item["checks"]))
    (folder/"导演案例.md").write_text("\n".join(lines)+"\n",encoding="utf8")

