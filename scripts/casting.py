"""从共用角色卡建立定妆与同源转面资产。只编译本地文本。"""
import re

from en_prompt import assert_english
from fieldspec import fields, optional, require, words


def expand(data):
    cards = data.pop("casting", {})
    require(isinstance(cards, dict), "casting 需角色映射")
    if not cards:
        return
    assets = data.setdefault("assets", {})
    require(isinstance(assets,dict), "assets 需对象")
    for name, card in cards.items():
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,44}",name), "casting 请用英文角色编号")
        fields(card,"age identity face hair wardrobe accessory signature speech path views outfits",name)
        age = card.get("age")
        require(type(age) is int and 0 <= age <= 125, f"{name}.age 应为年龄整数")
        optional(card,"signature path views",name)
        identity,face,hair,outfit,detail = [words(card.get(k),name+"."+k).rstrip(".")
                                          for k in ("identity","face","hair","wardrobe","accessory")]
        desc = (f"{name}, {age}, {identity}, has {face}. "
                f"Keep {hair}, {outfit} and {detail} consistent.")
        if card.get("signature"):
            desc += " " + card["signature"].strip().rstrip(".") + "."
        assert_english(desc,name)
        views = name+"Views"
        require(not {views,name} & assets.keys(), f"{name} 角色卡与已有资产重名")
        main = dict(role="character",ratio="9:16",path=card.get("path",f"art/{name}.png"),
                    desc=desc,draw=desc+" One full-length three-quarter portrait at eye level. "
                    "Soft side light on a plain neutral background. Relaxed hands clear of the clothes. "
                    "Keep asymmetry and age cues visible.")
        if "speech" in card:
            main["speech"]=card["speech"]
        assets[name]=main
        assets[views]=dict(role="character",ratio="16:9",path=card.get("views",f"art/{views}.png"),
                           desc=desc,draw=desc+" One unlabelled wardrobe turnaround sheet. "
                           "Three full-length views of the same person in order: front, left profile, back. "
                           "Match head height, stance, lighting and scale across views. Preserve anatomical sides.",
                           purpose={name:"Use this approved portrait for the face, proportions and costume."},
                           **{"from":[name]})


        outfits=card.get("outfits",{})
        require(isinstance(outfits,dict),name+" outfits 应为对象")
        for code,look in outfits.items():
            fields(look,"path wardrobe accessory",code)
            require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,44}",code) and code not in assets,"服装资产编号冲突")
            change=words(look.get("wardrobe"),code)
            acc=words(look.get("accessory",detail),code)
            text=assert_english(f"{name}, {age}, {identity}, has {face}. Keep {hair}. Wardrobe: {change}. Accessories: {acc}.")
            assets[code]=dict(role="character",outfit_for=name,path=words(look.get("path"),code),
                ratio="9:16",desc=text,draw=text+" Full-length costume portrait on a plain background.",
                purpose={name:"Retain only the identity, age, hair and build. Replace clothing and accessories as specified."},
                **{"from":[name]})
