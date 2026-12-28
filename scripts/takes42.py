"""离线预检与有限并行的动作试拍。由现有驱动锁定账户、生成和写任务记录。"""
import json,sys,subprocess,time,hashlib,os
from pathlib import Path
from fieldspec import load_plan,require
from director import main as director,cli_path
from measure40 import digest,metadata


def eligible(doctor):
    rows=[p for p in doctor["profiles"] if p.get("enabled") and p.get("auth_ok") is True and not p.get("busy")
          and not p.get("video_cooldown_left") and ((p.get("quota") or {}).get("weekly_used_pct") or 0)<100]
    return [p["name"] for p in sorted(rows,key=lambda p:(p.get("video_24h_count") or 0,p.get("last_used") or 0,p["name"]))]


def call(cli,*args):
    r=subprocess.run([sys.executable,"-X","utf8",str(cli),*map(str,args)],capture_output=True,encoding="utf8",errors="replace")
    reply=json.loads(r.stdout)
    require(not r.returncode and reply.get("ok"),"驱动未确认，先查任务和本地输出")
    return reply


def status(path):
    rec=load_plan(path)
    if not rec.get("job_id"):return dict(state="unknown")
    log=Path(rec["log_file"]).with_suffix(".json")
    if not log.is_file():return dict(state="unknown")
    job=load_plan(log)
    require(rec["job_id"]==job["job_id"],"任务 ID 不匹配")
    state=job["status"]
    result=dict(state=state,id=job["job_id"],code=job.get("error_code"))
    if state=="completed":
        dst=Path(rec["output"])
        require(dst.is_file() and Path(job["payload"]["output_path"]).resolve()==dst.resolve(),"成品与任务不匹配")
        result["media"]=metadata(dst)
    if state=="failed":
        msg=str(job.get("error") or "").lower()
        result["reason"]="quota" if any(t in msg for t in ("额度","quota","video limit")) else "review"
    return result


def preflight(episode,cid,cli):
    item=director(["video",str(episode),cid,"--check","--muse",str(cli)])
    require(item["mode"] in ("motion","new"),"仅支持独立试拍或动作参照")
    require(not item["clip"].get("join")=="action","实帧续拍请走原导演入口")
    raw=load_plan(episode)
    require(not raw.get("production",{}).get("route") and not raw.get("production",{}).get("remake"),
            "已绑定发行或按集改编的工程请走原导演提交入口")
    key=dict(prompt=item["request"],refs=[digest(f["path"]) for f in item["files"]])
    return item,hashlib.sha256(json.dumps(key,sort_keys=True).encode()).hexdigest()


def dispatch(episode,ids,out,submit=False,greenlight=False,parallel=2,muse=None,approvals=None,allow_pixels=False):
    require(1<=parallel<=3 and ids and len(ids)==len(set(ids)),"选择 1–3 路并行，片段编号不能重复")
    cli=cli_path(muse)
    checks=[(k,*preflight(episode,k,cli)) for k in ids]
    require(not submit or greenlight,"提交需要同时指定 --submit 和 --greenlight")
    if not submit:return [dict(clip=k,signature=s,prompt=item["request"],files=item["files"],submitted=False) for k,item,s in checks]
    out.mkdir(parents=True,exist_ok=True)
    guard=out/"dispatch.lock"
    with guard.open("x") as lock:lock.write(str(os.getpid()))
    try:
        pending=0;used=set();result=[];known={}
        for f in out.glob("*.ticket"):
            r=load_plan(f);st=status(f)
            known[r["signature"]]=st
            if st["state"] in ("running","queued","unknown"):
                pending+=1;used.add(r.get("profile"))
        for cid,item,sig in checks:
            if sig not in known and item["mode"]=="motion":
                from bind42 import validate_reference
                record=(approvals or {}).get(cid)
                require(record,"动作试拍需要已复核的示范清单")
                validate_reference(item["files"][0]["path"],load_plan(record),item["clip"],item["ratio"],allow_pixels)
        for cid,item,sig in checks:
            if sig in known:
                result.append(dict(clip=cid,**known[sig]));continue
            dst=(out/(cid+".mp4")).resolve()
            ticket=out/(cid+".ticket")
            require(not ticket.exists() and not dst.exists(),"已有同名任务或成片，请先复核")
            if pending>=parallel:
                result.append(dict(clip=cid,state="deferred"));continue
            available=[v for v in eligible(call(cli,"doctor")) if v not in used]
            if not available:
                result.append(dict(clip=cid,state="no_profile"));continue
            profile=available[0]
            pf=out/(cid+".prompt.txt");pf.write_text(item["request"],"utf8")
            note=dict(profile=profile,output=str(dst),signature=sig,created=int(time.time()))
            with ticket.open("x",encoding="utf8") as handle:json.dump(note,handle)
            args=["video","--mode","directed","--prompt-file",pf,"--output",dst,"--profile",profile,"--async"]
            for f in item["files"]:args+=["--ref",f["path"]]
            reply=call(cli,*args)
            note.update({k:reply[k] for k in ["job_id","log_file"]})
            temp=ticket.with_suffix(".new")
            temp.write_text(json.dumps(note,ensure_ascii=False),"utf8");temp.replace(ticket)
            used.add(profile);pending+=1
            known[sig]=dict(id=reply["job_id"],state="submitted")
            result.append(dict(clip=cid,**known[sig]))
        return result
    finally:
        guard.unlink(missing_ok=True)
