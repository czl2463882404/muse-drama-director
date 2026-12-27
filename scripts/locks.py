"""V3.4 物件和角色的显式连续性约束。只核对声明和附件，不推断实际画面。"""
import re
from fieldspec import names, require, fields, lookup, words
from en_prompt import assert_english


def english(value, key):
    return assert_english(words(value,key), key)


def validate(plan):
    assets=plan.get("assets",{})
    for key,state in plan.get("states",{}).items():
        parts=state.get("parts")
        if "parts" not in state:
            require(all("positions" not in v for v in state["variants"].values()),key+" 缺 parts")
            continue
        require(isinstance(parts,dict) and parts and "anchor" in state,key+" 需要部件表和固定特征")
        for name,mark in parts.items():
            require(re.fullmatch("[A-Za-z][A-Za-z0-9_-]*",name),key+" 部件编号需英文")
            english(mark,key)
        refs={}
        for version,v in state["variants"].items():
            where=key+"/"+version
            pos=v.get("positions")
            require(isinstance(pos,dict) and pos.keys()==parts.keys(),where+" 部件缺失或新增，离画也要保留编号")
            if "ref" in v:
                ref=lookup(assets,v["ref"],{"prop"},where)
                require(ref.get("path"),where+" 物件状态图需文件")
                previous=refs.setdefault(ref["path"],pos)
                require(previous==pos,where+" 不同位置或持物状态不能共用同一张落稳图")
            for slot in pos.values():
                fields(slot,"owner hand grip orientation place",where)
                english(slot.get("orientation"),where)
                if "owner" in slot:
                    owner=slot["owner"]
                    lookup(assets,owner,{"character"},where)
                    english(owner,where)
                    require(slot.get("hand") in ("left","right","both") and "place" not in slot,
                            where+" 持有者需注明 left/right/both，不能同时落地")
                    english(slot.get("grip"),where)
                else:
                    require("hand" not in slot and "grip" not in slot,where+" 无人持有不能有抓握")
                    english(slot.get("place"),where)


def describe(state,version,refs,visible=None):
    result=[]
    for name,mark in state["parts"].items():
        if visible is not None and name not in visible:
            continue
        p=state["variants"][version]["positions"][name]
        if "owner" in p:
            who=p["owner"]
            require(who in refs,who+" 持物时需要角色参考")
            side="both hands" if p["hand"]=="both" else p["hand"]+" hand"
            place=f"{who} holds it with the {side}, {p['grip']}" if side!="both hands" else f"{who} holds it with both hands, {p['grip']}"
        else:
            place=p["place"]
        result.append(f"{name} ({mark}): {place}, {p['orientation']}.")
    return " ".join(result)


def prepare(plan, clip, design, ordered):
    # 同一发声角色可在不同片段穿不同衣服。仅替换视觉附件，不修改说话人、声线和原角色映射。
    outfits=clip.get("wardrobe",{})
    require(isinstance(outfits,dict),"wardrobe 需要角色到定妆编号的映射")
    for actor,look in outfits.items():
        asset=lookup(plan["assets"],look,{"character"},"wardrobe")
        require(actor in clip.get("refs",[]) and asset.get("outfit_for")==actor and look not in ordered,
                f"{actor} 的服装版本与角色或附件冲突")
        ordered[ordered.index(actor)]=look
    targets=[]
    for b in clip["beats"]:
        for key,end in b.get("changes",{}).items():
            state=plan["states"][key]
            if "parts" in state:
                target=state["variants"][end].get("ref")
                if target:
                    targets.append(target)
    ordered.extend(targets)


def apply(plan, clip, design, tags):
    for i,(b,card) in enumerate(zip(clip["beats"],design["beats"]),1):
        shown=b.get("show_parts",{})
        require(isinstance(shown,dict) and set(shown)<=b.get("focus",{}).keys(),"局部特写需绑定 focus")
        for key,subset in shown.items():
            require(names(subset,key) and set(subset)<=plan["states"][key].get("parts",{}).keys(),
                    key+" 特写部件不存在")
        for key,before in b.get("focus",{}).items():
            state=plan["states"][key]
            if "parts" not in state:
                continue
            opening=describe(state,before,clip.get("refs",[]),shown.get(key))
            if key in shown:
                opening="Frame only these object details. "+opening
            card["carry"]+=" "+opening
            card["labels"].append(["部件定位",opening])
            if key not in b.get("changes",{}):
                continue
            after=b["changes"][key]
            ref=state["variants"][after].get("ref")
            settle="By the end of this action"
            if ref:
                settle+=f", match the object in {tags[ref]}"
            else:
                settle+=", maintain this arrangement"
            settle+=". "+describe(state,after,clip.get("refs",[]),shown.get(key))+" Preserve the same parts without duplicates."
            card["prompt"]+=" "+settle
            card["labels"].append(["动作落稳",settle])
    for actor,look in clip.get("wardrobe",{}).items():
        design["beats"][0]["labels"].append(["衣橱",actor+" → "+look])


def inspect(clips):
    last={}
    for c in clips:
        b=c["clip"]
        reason=b.get("wardrobe_change")
        if reason is not None:
            words(reason,"换装依据")
        for actor in b.get("refs",[]):
            look=b.get("wardrobe",{}).get(actor,actor)
            if actor in last and last[actor]!=look:
                require(reason,f"{c['id']} {actor} 换装或换回原衣需 wardrobe_change")
                c["design"]["beats"][0]["labels"].append(["换装依据",reason])
            last[actor]=look
