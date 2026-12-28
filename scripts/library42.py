"""按镜头读取源片或成片。同一目录只续跑同一文件、模型和边界。"""
from pathlib import Path
import json,os
from measure40 import digest,metadata,scan
from fieldspec import require,load_plan
from kinematics42 import extract

def store(path,data):
    path=Path(path)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2),'utf8')
    os.replace(tmp,path)


def catalogue(cfg,out):
    from director40 import source_shots,measured
    path=Path(cfg["source"]);m=measured(path,cfg.get("source_cache"))
    fps=m["fps"]
    if cfg.get("shots"):
        rows=cfg["shots"]
    else:
        rows=[dict(id=r["id"],first=round(r["start"]*fps),end=round(r["end"]*fps))
              for r in source_shots(m,cfg.get("rea"))]
    want=set(map(str,cfg.get("select",[])))
    rows=[r for r in rows if not want or str(r["id"]) in want]
    ids=set()
    for r in rows:
        key=str(r["id"])
        require(key not in ids and key and all(c.isalnum() or c in "_-" for c in key),"镜头编号重复或无效")
        ids.add(key)
        require(0<=r["first"]<r["end"]<=m["frames"],"镜头越界")
    require(rows and want<=ids,"镜头编号未找到，保留前导零")
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    paths=cfg.get("models",{})
    limit=cfg.get("limit",2)
    head=dict(version="4.2",sha256=m["sha256"],fps=fps,models={k:digest(v) for k,v in paths.items()},
              limit=limit,shots=rows)
    meta=out/"selection.json"
    if meta.exists():require(load_plan(meta)==head,"片源、镜头或模型已变，请另建分析目录")
    else:
        require(not any(out.iterdir()),"目标目录须为空")
        store(meta,head)
    records=[]
    for r in rows:
        target=out/("shot-"+str(r["id"])+".json")
        a,b=r["first"],r["end"]
        if target.exists():
            t=load_plan(target)
            require(t["sha256"]==head["sha256"] and t["models"]==head["models"] and
                    (t["start"],t["end"],len(t["samples"]))==(a,b,b-a),"缓存来源不一致")
        else:
            t=extract(path,a,b,paths,limit,m)
            store(target,t)
        coverage={k:max([s["coverage"] for s in t["tracks"].values() if s["kind"]==k] or [0]) for k in paths}
        usable={k:max([round((s["count"]-s["ambiguous"])/(b-a),5) for s in t["tracks"].values()
                       if s["kind"]==k] or [0]) for k in paths}
        flags=[]
        if not paths:flags.append("未启用人物模型，仅测背景")
        elif not any(c>=.65 for c in usable.values()):flags.append("缺少稳定主体，选区补跟或人工复核")
        if any(s["ambiguous"] for s in t["tracks"].values()):flags.append("轨迹交叉，核对角色")
        if t["background"]["coverage"]<.6:flags.append("背景特征不足")
        if b-a<4*fps:flags.append("短拍，保留剪入点")
        if b-a>30*fps:flags.append("超长，按落稳点拆分")
        if any(x["change"]>45 for x in t["samples"][1:]):flags.append("疑似镜内切点或闪光")
        records.append(dict(**r,file=target.name,duration=t["duration"],coverage=coverage,usable=usable,
                            camera=t["background"],flags=flags,tracks=list(t["tracks"]),approved=False))
        print(target.name,len(records),"/",len(rows),flush=True)
    store(out/"catalogue.json",dict(source_sha256=m["sha256"],fps=fps,items=records))
    return records
