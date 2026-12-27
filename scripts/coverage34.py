"""从双人对白的切镜点推导同轴机位和可编辑三维轨道。"""
import argparse
from pathlib import Path
import json
from fieldspec import require,lookup
from story import compile_plan,read_episode


def layout(plan,item,left,right):
    require(left!=right and item["ratio"] in ("9:16","16:9"),"双人不同名，竖屏或横屏")
    for who in (left,right):
        lookup(plan["assets"],who,{"character"},"双人预演")
        require(who in item["clip"]["refs"],"两位演员都须属于本段")
    duration=item["duration"]
    require(duration>=4,"至少 4 秒")
    vertical=item["ratio"]=="9:16"
    actors=[]
    for name,x,yaw,color in [(left,-.76,0,"#15817B"),(right,.76,180,"#BD653A")]:
        keys=[[0,[x,0,0],yaw,"neutral"]]
        for beat,(start,end) in zip(item["clip"]["beats"],item["times"]):
            if beat.get("speaker")==name and not beat.get("offscreen"):
                keys.append([(start+end)/2,[x,0,0],yaw,"speak"])
            keys.append([end,[x,0,0],yaw,"neutral"])
        actors.append(dict(name=name,color=color,keys=keys))
    groups=[]
    for beat,(start,end) in zip(item["clip"]["beats"],item["times"]):
        if not start or beat.get("cut"):
            groups.append(dict(start=start,beats=[]))
        groups[-1]["beats"].append(beat)
        groups[-1]["end"]=end
    shots=[]
    notes=[]
    for j,g in enumerate(groups):
        visible={b["speaker"] for b in g["beats"] if b.get("speaker") and not b.get("offscreen")}
        focus=next(iter(visible)) if j and len(visible)==1 and visible<={left,right} else None
        if focus:
            sign=1 if focus==right else -1
            eye=[-sign*1.34,1.60,.51]
            aim=[sign*.45,1.43,.05]
            lens=65 if vertical else 48
        else:
            eye=[0,1.48,3.25]
            aim=[0,1.05 if vertical else 1.41,0]
            lens=43 if vertical else 43
        shots.append([[t,eye,aim,lens] for t in (g["start"],g["end"])])
        notes.append(dict(start=g["start"],end=g["end"],focus=focus or "two-shot",lens=lens,
                          axis="+Z",dialogue=[b["line"] for b in g["beats"] if "line" in b]))
    result=dict(title=plan["title"],duration=duration,ratio=item["ratio"],shots=shots,actors=actors,
           blocks=[[[0,-.09,0],[12,.18,10],"#89969A"],[[0,1.6,-2.8],[10,3.2,.15],"#B7C2CA"],
                   [[-1.86,1.5,-2.6],[.17,3,.15],"#314962"],[[1.86,1.5,-2.6],[.17,3,.15],"#314962"]])
    for sign in (-1,1):
        result["blocks"].extend([[[sign*2.65,1.68,0],[.15,3.36,6],"#91AAA9"],
                                 [[sign*2.52,1.72,-.84],[.09,1.25,1.15],"#405664"],
                                 [[sign*2.46,1.72,-.84],[.06,1.13,1.04],"#BEDBDD"]])
    return result,notes


def build(plan,clip,left,right,out,video=False):
    data=read_episode(plan)
    item=next((c for c in compile_plan(data,plan.parent) if c["id"]==clip),None)
    require(item,"未知片段")
    scene,notes=layout(data,item,left,right)
    out.mkdir(parents=True,exist_ok=False)
    for name,val in (("scene.json",scene),("cameras.json",notes)):
        (out/name).write_text(json.dumps(val,ensure_ascii=False,indent=2),encoding="utf8")
    if video:
        import previs
        return previs.render(scene,out/"blocking.mp4",reference=True)
    return dict(shots=len(notes),scene=str(out/"scene.json"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("plan","clip","left","right"):
        p.add_argument(name,type=Path if name=="plan" else str)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--video",action="store_true")
    try:
        print(json.dumps(build(**vars(p.parse_args())),ensure_ascii=False))
    except (ValueError,TypeError,KeyError,OSError) as e:
        p.error(str(e))
