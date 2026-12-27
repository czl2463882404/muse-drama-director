"""离线比较待改编短剧。先列片段依据和改编风险，缺材料不自动判优。"""
import argparse
import json
from pathlib import Path
from fieldspec import fields, load_plan, words, require

AXES={"conflict":"冲突与动机","action":"关键动作","locale":"本土化可行性",
      "reveal":"反转因果","ending":"原集尾与下集承接","production":"场景与制作负担"}
LEVELS={"keep":"可保留","rewrite":"可等效改写","unknown":"证据不足","blocked":"核心条件不成立"}


def evaluate(card):
    fields(card,"title region episode scope seconds checks","选片记录")
    title=words(card.get("title"),"片名")
    words(card.get("region"),"市场")
    words(card.get("scope"),"实际看过的范围")
    require(type(card["episode"]) is int and card["episode"]>0,"集号无效")
    length=card["seconds"]
    require(type(length) in (int,float) and 0<length<float("inf"),"片长无效")
    checks=card["checks"]
    require(isinstance(checks,dict) and set(checks)==set(AXES),"选片需逐项说明六个维度")
    groups={key:[] for key in LEVELS}
    for key, label in AXES.items():
        row=checks[key]
        fields(row,"level at observation transfer",label)
        level=row["level"]
        require(level in LEVELS,label+" 判断无效")
        if level!="unknown" or row.get("at") is not None:
            t=row.get("at")
            require(type(t) in (int,float) and 0<=t<length,label+" 原片时间无效")
        words(row.get("observation"),label+" 依据")
        words(row.get("transfer"),label+" 改法或待查项")
        groups[level].append(label)
    if groups["blocked"]:
        verdict="暂缓"
    elif groups["unknown"]:
        verdict="补看后再定"
    elif groups["rewrite"]:
        verdict="先试改关键场"
    else:
        verdict="优先试改"
    return dict(title=title,verdict=verdict,groups=groups,card=card)


def compare(cards):
    require(isinstance(cards,list) and cards,"需要候选数组")
    results=[evaluate(c) for c in cards]
    order=["优先试改","先试改关键场","补看后再定","暂缓"]
    results.sort(key=lambda x: (order.index(x["verdict"]),len(x["groups"]["rewrite"])))
    lines=["# 选片对照", "", "按实际看过的范围判断。结论不代表市场热度或播放量预测。",""]
    for item in results:
        c=item["card"]
        from casebook import search,methods
        query=" ".join(v["observation"]+" "+v["transfer"] for v in c["checks"].values() if v["level"]!="unknown")
        matches=search(query,curated=True,limit=3) if query.strip() else []
        item["case_candidates"]=[{k:r[k] for k in ("id","title","url","guide","matched","evidence")} for r in matches]
        lines += [f'## {item["title"]} · {item["verdict"]}',"",
                  f'{c["region"]} · 第 {c["episode"]} 集 · {c["scope"]}',""]
        for key,label in AXES.items():
            row=c["checks"][key]
            stamp=f'{row["at"]:g}s' if row.get("at") is not None else "待补证"
            lines += [f'- **{label}**　{LEVELS[row["level"]]}　{stamp}　{row["observation"]}　{row["transfer"]}']
        if matches:
            lines+=["","导演参考（不影响选片判断）",""]
            for r in matches:
                case=methods()[r["id"]]
                lines.append(f'- [{case["label"]}]({case["original"] or case["source"]})　{case["scope"]}　{r["guide"]}')
        lines.append("")
    return results,"\n".join(lines)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("candidates",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    try:
        data,doc=compare(load_plan(args.candidates))
        args.out.mkdir(parents=True,exist_ok=False)
        (args.out/"选片对照.md").write_text(doc,encoding="utf8")
        (args.out/"选片对照.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
        print(doc)
    except (KeyError,OSError,TypeError,ValueError) as exc:
        p.error(str(exc))

