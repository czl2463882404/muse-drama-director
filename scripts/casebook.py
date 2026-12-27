"""V3.4 导演案例。外部索引只供检索，编译仅使用本地整理的手法。"""
import argparse
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from fieldspec import load_plan, require
from en_prompt import assert_english

HOME = Path(__file__).resolve().parents[1] / "assets" / "casebook"
INDEX = HOME / "index.json"
UPSTREAM = "https://github.com/xianyu110/awesome-muse-video-2-prompts"
# 双语提示词只用于提取信号，明确区分 action / reaction / live action。
SIGNALS = {
    "dialogue": ("对白|对话|对戏|双人|交谈|双人戏", r"dialogue|conversation|discuss(?:ion)?|two[- ]person|exchange"),
    "conflict": ("争吵|冲突|对峙|争执|吵架|质问|对抗", r"argu(?:e|es|ment)|confrontation|conflict|dispute|standoff"),
    "reverse": ("正反打|反打|越肩|过肩", r"reverse(?: shot)?|over[- ]the[- ]shoulder|two[- ]camera"),
    "negotiation": ("谈判|面试|试镜|条款|合同|协议|交易|报价", r"negotiat(?:e|ion|ing)|contract|clause|terms|deal|interview|audition|fine print|agreement"),
    "reaction": ("表演|反应|微表情|情绪|停顿|听者|垂眼", r"reactions?|listener|eyebrows?|micro[- ]?expressions?|expression|takes? a breath|blinks?|hesitates?|gaze|eyes?"),
    "reveal": ("揭示|反转|揭晓|揭示|揭穿|证据|秘密|真相|认出", r"reveal(?:s|ed)?|twist|evidence|secret|discovers?|realizes?|recognizes?"),
    "discovery": ("发现|找出|辨认|认出|线索|拆开|取出|看到|视角|第一人称", r"notices?|discovers?|finds?|spots?|recognizes?|pov|first[- ]person|point of view|uncovers?"),
    "family": ("家庭|父亲|母亲|姐妹|亲子|夫妻|婚姻", r"family|parents?|father|mother|daughter|husband|wife|marriage|sisters?|siblings?"),
    "prop": ("道具|物件|证据|文件|协议|合影|照片|信封|纸张|杯子|戒指|碎片|项链", r"props?|folder|paper|contract|photo(?:graph)?|ring|glass|phone|letter|cup|document|envelope|shard|key|evidence"),
    "handoff": ("交接|换手|传递|递给|接过|交给|拿起|拾起|移交|松手|递出|放下|推给|滑杯|转交", r"hand[- ]?off|hands? (?:over|off|the|her|him|a)|passes? (?:it|the|a|her|him)|slides?|releases?|picks? up|lifts?|sets? down|puts? down|transfers?|takes? (?:it|the|a) from"),
    "contact": ("接触|碰触|抓住|抓握|握住|手腕|按住|挡住|手指|触碰|指向", r"contact|touch(?:es)?|grasps?|grips?|catches|wrist|finger(?:s|tips?)?|thumb|taps?|holds?|places?"),
    "voices": ("画外|口型|声线|配音|旁白|音色|说话人|原声", r"speakers?|voices?|lips?|lip[- ]?sync|off[- ]screen|voiceover|narration"),
    "task": ("家务|烘焙|打烊|烹饪|家常|做饭|缝纫|工作台|剪裁|修理", r"bake(?:s|ry)?|cooks?|chops?|repairs?|wipes?|folds?|stitches?|sews?|cleaning|prepares?|packing|kneads?|workbench|mixes|stirs?"),
    "monologue": ("独白|告别|告白|忏悔", r"monologue|confession|confesses|farewell|goodbye"),
    "ending": ("悬念|集尾|结尾|末镜|尾钩|收尾|留钩", r"cliffhanger|last line|final beat|ending|last words|payoff|cliff"),
    "closeup": ("近景|特写|微距", r"close[- ]?ups?|macro|tight on|tight shot"),
    "crowd": ("多人|群像|围观|群演|旁观|宴会|众人", r"crowd|bystanders?|onlookers?|banquet|witnesses|audience"),
    "continuation": ("续拍|续写|尾帧|首尾帧|连续性|连戏|接缝|衔接", r"continuit[y]|continuation|continue seamlessly|last frame|final frame|match cut|previous shot"),
    "longtake": ("长镜|一镜到底|不切镜", r"one[- ]take|long take|single[- ]take|unbroken shot|continuous (?:take|shot)"),
    "pursuit": ("追逐|追赶|追车|追击|反超|竞速",r"chases?|chasing|pursues?|pursuit|overtakes?|racing|outruns?"),
    "scale": ("巨型|巨物|尺度|巨兽|巨龙|庞然大物", r"colossal|towering|gigantic|giant|titanic|enormous"),
    "combat": ("武打|打戏|格斗|战斗|决斗|剑斗", r"fight(?:s|ing)?|martial arts|combat|duel|swordplay|punch(?:es)?"),
    "fantasy": ("奇幻|魔法|仙侠|玄幻|狼人|吸血鬼|诅咒|龙族", r"fantasy|magic(?:al)?|dragon|werewolf|vampire|witch|curse|spell"),
    "office": ("公司|办公室|职场|总裁|会议室", r"office|boardroom|ceo|corporate|office desk"),
    "city": ("都市|城市|街景|纽约", r"street|skyline|new york|urban|city"),
    "identity": ("一致性|定妆|身份|锁脸|角色参考", r"consistency|identity|character reference|same (?:face|person|character)"),
}
PATTERNS = {k: re.compile(zh + r"|(?<![a-z])(?:" + en + r")(?![a-z])", re.I)
            for k, (zh,en) in SIGNALS.items()}
LABELS = {k: zh.split("|")[0] for k,(zh,_) in SIGNALS.items()}


def tags(text):
    hit={k for k,rx in PATTERNS.items() if rx.search(text)}
    if "combat" in hit and re.search(r"no (?:fight|combat|chase)s?\b",text,re.I):
        hit.discard("combat")
    return hit


def url(value):
    if not value or not isinstance(value,str) or re.search(r'[\s\\<>"]',value):
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme=="https" and parsed.hostname and not parsed.username:
            return value
    except ValueError:
        pass
    return None


@lru_cache(maxsize=1)
def methods():
    data=load_plan(HOME/"methods.json")
    result={}
    for card in data:
        key=card["id"]
        require(re.fullmatch("[a-f0-9]{10}",key) and key not in result,"精选案例编号无效")
        require(card["evidence"] in ("sampled","prompt") and set(card["tags"]) <= SIGNALS.keys(),"精选标签无效")
        require(url(card["source"]) and (not card["original"] or url(card["original"])),"案例来源需 HTTPS")
        cue=assert_english(card["cue"],"导演手法")
        require(cue.isascii() and len(cue)<=180 and not re.search(r'[@<>"{}]|https?:|www\.',cue,re.I),
                "手法只能包含简短英文调度")
        result[key]=card
    return result


def build(snapshot, out):
    """离线生成衍生索引。禁止导入外部文本为表演指令，写新文件供人工比对。"""
    require(not out.exists(),"索引已存在，请另存后比较")
    raw=snapshot.read_bytes()
    data=json.loads(raw)
    require(data.get("name")=="awesome-muse-video-2-prompts" and isinstance(data.get("cases"),list)
            and data["cases"] and data["count"]==len(data["cases"]),"快照名称、条数或格式错误")
    seen=set()
    records=[]
    for case in data["cases"]:
        key=case["id"]
        require(re.fullmatch("[0-9a-f]{10}",key) and key not in seen,"快照编号非法或重复")
        seen.add(key)
        src=case["source"]
        prompt=(case.get("prompt") or "").strip()
        trans=case.get("title_i18n") or {}
        title=case.get("title_zh") or trans.get("zh") or case["title"]
        en=case.get("title_en") or trans.get("en") or case["title"]
        text=" ".join([title,en,prompt])
        hints=tags(text)
        if key in methods():
            hints=set(methods()[key]["tags"])
        video=url(case.get("video_url"))
        media=video if video and urlsplit(video).path.lower().endswith(".mp4") else None
        duration=re.fullmatch(r"(\d+(?:\.\d+)?)s?",str(case.get("duration")))
        records.append(dict(id=key,title=title[:140],en=en[:160],model=case["model"],source=src["repo"],
                     url=url(case.get("original_url")) or url(src.get("url")),author=(case.get("author") or {}).get("name"),
                     tags=sorted(hints),ratio=case.get("ratio"),seconds=float(duration[1]) if duration else None,
                     has_prompt=bool(prompt),inspired=bool(re.search(r"\binspired by\b",prompt,re.I)),
                     mp4=media,vertical_hint=bool(re.search(r"9\s*[:：]\s*16",prompt))))
    result=dict(schema=1,upstream=UPSTREAM,updated=data["updated_at"],sha256=sha256(raw).hexdigest(),
                missing_curated=sorted(methods().keys()-seen),records=records)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf8") as fp:
        json.dump(result,fp,ensure_ascii=False,separators=(",",":"))
    return stats(result)


def stats(index):
    records=index["records"]
    videos=[r for r in records if "video" in r["model"].lower() and r["has_prompt"]]
    paired=[r for r in videos if r["mp4"]]
    return dict(updated=index["updated"],total=len(records),video_prompts=len(videos),
                with_mp4=len(paired),vertical_mp4=sum(x["ratio"]=="9:16" for x in paired),
                selected=len(methods()),sampled=sum(x["evidence"]=="sampled" for x in methods().values()),
                missing=index["missing_curated"],sha256=index["sha256"])


@lru_cache(maxsize=1)
def library():
    data=load_plan(INDEX)
    require(data.get("schema")==1,"案例索引版本不符")
    return data


def search(query, *, ratio=None, paired=False, curated=False, sampled=False, limit=8, model="video", index=None):
    require(query.strip() and 1<=limit<=100,"请填搜索词，结果数为 1–100")
    q=query.strip().casefold()
    signals=tags(q)|{w for w in q.split() if w in SIGNALS}
    terms=set(q.split())
    results=[]
    for row in (index or library())["records"]:
        if model!="all" and model not in row["model"].lower():
            continue
        card=methods().get(row["id"])
        if curated and not card or sampled and (not card or card["evidence"]!="sampled"):
            continue
        if ratio and ratio!=row["ratio"] or paired and not (row["has_prompt"] and row["mp4"]):
            continue
        text=" ".join([row["id"],row["title"],row["en"],card["label"] if card else ""]).casefold()
        hits=signals.intersection(row["tags"])
        words=[w for w in terms if (re.search(r"(?<![a-z])"+re.escape(w)+r"(?![a-z])",text)
               if w.isascii() else w in text)]
        if not hits and not words:
            continue
        score=(16 if q in text and words else 0)+len(words)*3+len(hits)*5
        if card:
            score+=4*len(signals.intersection(card["tags"]))
            if card["method"] in signals:
                score+=5
        score+=3*bool(card)+bool(row["has_prompt"])+bool(row["mp4"])
        results.append(dict(**row,score=score,matched=sorted(hits),terms=sorted(words),
                      evidence=card["evidence"] if card else "index",guide=card["guide"] if card else None))
    return sorted(results,key=lambda r:(-r["score"],r["id"]))[:limit]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("stats")
    b=sub.add_parser("build")
    b.add_argument("snapshot",type=Path)
    b.add_argument("--out",type=Path,required=True)
    view=sub.add_parser("browse",help="导出可筛选的本地单页索引")
    view.add_argument("--out",type=Path,required=True)
    q=sub.add_parser("search")
    q.add_argument("query")
    q.add_argument("--ratio")
    q.add_argument("--model",choices=("video","image","all"),default="video")
    q.add_argument("--limit",type=int,default=8)
    for key in ("paired","curated","sampled"):
        q.add_argument("--"+key,action="store_true")
    try:
        args=vars(p.parse_args())
        action=args.pop("action")
        if action=="browse":
            from case_browser import export
            value=export(args["out"],library(),methods(),LABELS)
        elif action=="stats":
            value=stats(library())
        elif action=="build":
            value=build(**args)
        else:
            value=search(**args)
        print(json.dumps(value,ensure_ascii=False,indent=2))
    except (KeyError,TypeError,ValueError,AttributeError,OSError) as e:
        p.error(str(e))


if __name__=="__main__":
    main()
