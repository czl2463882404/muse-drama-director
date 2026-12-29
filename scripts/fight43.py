"""离线动作提示词。audit 只提文本风险，build 生成可复核的 V4.3 分拍和英文开拍包。"""
import argparse
import json
import math
from pathlib import Path
import re
import sys

from action41 import STEPS
from camera43 import propose, text
from fieldspec import fields, load_plan, require, words

# Ignore quoted dialogue and common negative clauses in plain-text audits.
def audit(prompt):
    s=re.sub(r'"[^"\n]*"|“[^”]*”', ' ',prompt)
    s=re.sub(r'(?i)\b(?:avoid|never|without|no|do not)\b[^.!?\n;]*|(?:禁止|避免|不要|不可)[^。！？\n；]*',' ',s)
    def has(p):return re.search(p,s,re.I) is not None
    out=[]
    def warn(name,why,fix):
        out.append(dict(code=name,reason=why,fix=fix))
    locked=has(r"\b(?:fixed|locked[- ]off|static|lock the camera)\b|固定机位|锁死机位")
    if locked and has(r"\b(?:orbit|whip pan|dutch tilt|dolly in|push.in|crane shot|camera rolls?|tilt the camera)\b|环绕|急推|甩镜|快速倾斜"):
        warn("机位冲突","检测到固定机位与主动镜头运动并存","锁定机位，或把运动放到有明确切点的下一镜")
    if has(r"\b(?:kick\w*|punch\w*|slam\w*|grappl\w*|shove\w*|fight\w*|wrist|swing\w*|forearm|baton)\b|打斗|格斗|挥拳|手腕|前臂|夺棍"):
        if not re.search(r"\d+(?:\.\d+)?\s*[-–—~至]\s*\d+(?:\.\d+)?\s*(?:s\b|秒)",s,re.I):
            warn("无阶段时码","正文只有动作描述，未读到阶段时段","为接近、接触、反应、脱离标拍内时间")
        if not has(r"\b(?:brace\w*|plant\w*|weight|heel\w*|pivot\w*|footing|stance|balance\w*|support\w*|both feet|base of support)\b|支撑|重心|脚跟|落脚"):
            warn("缺支撑信息","未读到落脚、支点或重心变化","写出谁先稳住以及另一人向哪里失衡")
        if not has(r"\b(?:touch\w*|block\w*|contact|meet\w*|hit\w*|catch\w*|intercept\w*|miss\w*|duck\w*|clash\w*)\b|接触|挡住|落空|接住|避开"):
            warn("接触不明","未读到接触或明确落空","写清接触对象、部位和触发条件")
        if not has(r"\b(?:recoil\w*|flinch\w*|buckl\w*|fold\w*|stagger\w*|slid\w*|fall\w*|land\w*|roll\w*|stumble\w*|sink\w*|yield\w*)\b|后退|失衡|倒地|踉跄|弹开"):
            warn("缺对方反应","未读到明确的反馈动作","给对手写一个由接触触发、能看到的身体变化")
    if has(r"shatter\w*|smash\w*|碎裂|破碎") and has(r"\b(?:kick|shove|punch)\w*|踢|推倒"):
        warn("多次独立交互","破碎和下一次身体接触在同一提示中","物件落稳或离手后另起一拍，继承残片和手的状态")
    if has(r"\b(?:baton|stick|club prop)\b|短棍") and has(r"\b(?:drops?|falls? free)\b|脱手") and has(r"\b(?:ankle|behind|sweep|elbow)\b|扫腿|肘击"):
        warn("多次独立交互","道具脱手和另一种身体交锋出现在同一提示中","先明确道具去向，另拍落地或反应")
    return out


def sentence(s,key):
    return text(s,key).rstrip(".")+"."


def compose(source):
    fields(source,"title ratio look assets takes","fight")
    require(isinstance(source.get("takes"),list) and source["takes"],"需要交锋表")
    assets=source["assets"]
    require(isinstance(assets,dict),"assets 需为角色和场景字典")
    episode=dict(title=text(source["title"],"title"),locale="en-US",ratio=source.get("ratio","9:16"),
                 look=text(source["look"],"look"),production=dict(storyboards="auto"),assets=assets,clips=[])
    sheet=dict(version="4.3",ratio=episode["ratio"],camera_examples=True,initial={},reflow=False,beats=[])
    done={};cursor=0
    for t in source["takes"]:
        fields(t,"id seconds scene left right extras still shot actor target part side timing beats support "
                 "sound cue avoid basis checked from state_in state_out reset camera","交锋")
        key=words(t["id"],"id")
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,45}",key) and
                key.casefold() not in {k.casefold() for k in done},"片段编号无效或重复")
        duration=t["seconds"]
        require(type(duration)==int and 4<=duration<=7,"单次交锋使用 4 至 7 秒，复杂动作请在落稳后另拍")
        for name in ("left","right","scene"):
            require(t[name] in assets and assets[t[name]]["role"]==("place" if name=="scene" else "character"),
                    "站位须绑定两位角色和一个场景")
        require(t["left"]!=t["right"],"左右人物重复")
        require(type(t.get("checked",False)) is bool,"checked 必须为布尔值")
        extras=t.get("extras",[])
        require(isinstance(extras,list) and all(x in assets for x in extras),"额外参考未登记")
        refs=[t["left"],t["right"],t["scene"],*extras]
        require(len(set(refs))==len(refs),"参考重复")
        require(t["actor"] in refs[:2] and t["target"] in refs and t["actor"]!=t["target"]
                and assets[t["target"]]["role"] in ("character","prop"),"动作双方归属不符")
        require(t["target"] in refs[:2] or assets[t["target"]]["role"]=="prop",
                "额外人物只作背景，需另排下一轮交锋")
        require(not (t.get("from") and t.get("reset")),"不能同时续接和重置")
        for field in ("still","part","support","shot","state_in","state_out","sound","side"):
            text(t.get(field),field)
        require(isinstance(t.get("avoid",[]),list),"avoid 需要数组")
        points=t["timing"]
        require(isinstance(points,list) and len(points)==6 and all(type(x) in (float,int) and math.isfinite(x) for x in points)
                and points[0]==0 and points[-1]<duration and all(a<b for a,b in zip(points,points[1:])),
                "六个拍内时间必须从零严格递增且留出落稳余量")
        require(all(round(a*24)<round(b*24) for a,b in zip(points,points[1:]+[duration])),
                "同一帧无法装下两个阶段，请放宽时间")
        require(points[3]-points[2]<=.45+1e-6,"反应与受力相隔过长，核对节拍")
        require(t["cue"] in STEPS,"拟音需要指向一个可见阶段")
        fields(t["beats"]," ".join(STEPS),"动作阶段")
        acts=[sentence(t["beats"].get(k),k) for k in STEPS]
        require(len(set(x.lower() for x in acts))==6,"不能用相同内容填充多个动作阶段")
        require(not any(t["still"].strip().rstrip(".").casefold()==x.rstrip(".").casefold()
                        for x in [*acts[1:],t["state_out"]]),"首帧不能直接给出交锋后果")
        def mentions(name,s):
            return re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",s) is not None
        require(mentions(t["actor"]," ".join(acts[:3])) and mentions(t["target"]," ".join(acts[1:4])),
                "分拍要点名主动者与接触目标")
        require(mentions(t["part"].casefold(),acts[2].casefold()),"受力描述缺少指定部位或道具")
        require(all(mentions(n,t["still"]) for n in refs[:2]),"开场构图须可辨双方")
        state_in=text(t["state_in"],"入镜状态")
        state_out=text(t["state_out"],"离镜状态")
        if t.get("from"):
            prev=done.get(t["from"])
            require(prev and prev is source["takes"][len(done)-1],"接续必须指向上一拍")
            require(prev["state_out"]==t["state_in"],"交锋后果没有继承")
            require(all(prev[k]==t[k] for k in ("left","right","scene")),"接续站位或场景跳变")
        elif done:
            words(t.get("reset"),"换人或换轴需要画面依据")
        camera=t.get("camera","fixed")
        require(camera in ("fixed","track_left","track_right"),"只选一项主机位，禁止接触中环绕或滚转")
        named=f"{t['left']} on screen left and {t['right']} on screen right"
        b=dict(start=cursor,end=cursor+duration,bind=[key,1],kind="fight",source="script",
               basis=words(t["basis"],"动作依据"),verified=t.get("checked") is True,
               shot=sentence(t["shot"],"交锋目的"),line="",original_camera="")
        lens=propose(b)
        lens.update(subject=named,focus="both performers and the contact plane",start="full",end="full",
                    move=camera,speed="still" if camera=="fixed" else "steady",height="waist",
                    link="scene" if not done or t.get("reset") else "cut",checked=b["verified"],basis=b["basis"],
                    anchors=refs,avoid=t.get("avoid",[]))
        if done and t.get("reset"):b["new_scene"]=True
        b["lens"]=lens
        marks={}
        for i,phase in enumerate(STEPS):
            end=points[i+1] if i<5 else duration
            marks[phase]=f"{points[i]:g}-{end:g}s "+acts[i].rstrip(".")
        ev=dict(id=key,contact=True,actor=t["actor"],target=t["target"],part=text(t["part"],"部位"),
                side=text(t["side"],"侧别"),result=state_out,beats=marks,
                phases=["prepare","touch","force","release","settle"])
        b.update(events=[ev],blocking="One continuous take. "+sentence(state_in,"入镜状态")+" "+sentence(t["support"],"支撑")
                 +f" Readable contact: {ev['side']}, {ev['part']}.",
                 sound=f"At {points[STEPS.index(t['cue'])]:g}s, "+sentence(t["sound"],"拟音"))
        marks["settle"]+=". End position: "+state_out.rstrip(".")
        still=sentence(t["still"],"起幅")
        joined=" ".join([b["shot"],still,b["blocking"],*acts,state_out,t["sound"],episode["look"],
                         *(assets[k].get("desc","") for k in refs)])
        require(not re.search(r"(?i)\b(?:camera|dutch tilt|whip pan|orbit|dolly|jump cut|cut to|slow motion|speed ramp|tracking shot|push.in shot|zoom in)\b",joined),
                "机位或剪辑指令混入动作，改用 camera 字段")
        require(not any(x["code"]=="多次独立交互" for x in audit(joined)),
                "一拍包含多个高风险交互，请在道具离手后拆段")
        sheet["beats"].append(b)
        episode["clips"].append(dict(id=key,scene=t["scene"],refs=refs,casebook="off",
                                     beats=[dict(end=duration,shot=b["shot"],still=still)]))
        cursor+=duration;done[key]=t
    return episode,sheet


def build(path,out):
    from director40 import save,digest,plan,compile_episode
    from director import main as director
    episode,sheet=compose(load_plan(path))
    for item in episode["assets"].values():
        if item.get("path") and not Path(item["path"]).is_absolute():
            item["path"]=str((path.resolve().parent/item["path"]).resolve())
    out.mkdir(parents=True,exist_ok=False)
    base=out/"episode.json"
    save(base,episode)
    sheet["episode_sha256"]=digest(base)
    save(out/"fight.json",sheet)
    result=plan(sheet)
    save(out/"rehearsal.json",result)
    missing=[];direct_missing=[]
    if result["ready"]:
        target=out/"staged.json"
        compile_episode(sheet,base,target)
        receipt=director(["plan",str(target),"--out",str(out/"prompts")])
        missing=receipt.get("missing",[])
        files=sorted((out/"prompts").glob("*.muse.txt"))
        save(out/"audit.json",{p.name:audit(p.read_text("utf8")) for p in files if not p.name.startswith("image.")})
        # Provide an independent, offline prompt variant with the original cast and set only.
        direct=load_plan(target)
        direct["production"]["storyboards"]="manual"
        for c in direct["clips"]:
            beat=c["beats"][0]
            beat["shot"]="Opening: "+beat["still"]+" "+beat["shot"]
        save(out/"direct.json",direct)
        direct_receipt=director(["plan",str(out/"direct.json"),"--out",str(out/"direct")])
        direct_missing=direct_receipt.get("missing",[])
    return dict(ready=result["ready"],pending=result["pending"],issues=result["issues"],
                missing=missing,direct_missing=direct_missing,submitted=False)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("audit");a.add_argument("files",type=Path,nargs="+")
    b=sub.add_parser("build");b.add_argument("input",type=Path);b.add_argument("--out",type=Path,required=True)
    args=p.parse_args(argv)
    if args.command=="audit":
        return {str(f):audit(f.read_text("utf-8-sig")) for f in args.files}
    return build(args.input,args.out)


if __name__=="__main__":
    try:print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,TypeError,OSError) as e:
        print(str(e),file=sys.stderr)
        sys.exit(1)
