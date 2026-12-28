"""把已经目视复核的关键点视频绑定到原导演工程，保留同一资产根目录。"""
from pathlib import Path
from fieldspec import load_plan,require,words
from measure40 import digest,metadata
from story import compile_plan,read_episode,SIZES
from en_prompt import assert_english


def validate_reference(video,manifest,clip,ratio,allow_pixels=False):
    require(manifest.get("mode") in ("skeleton","clip"),"未知参照类型")
    require(manifest["mode"]!="clip" or allow_pixels,"原片像素未单独授权外发")
    require(manifest.get("reviewed") is True and str(manifest.get("basis") or "").strip(),"必须看过示范的起止、遮挡、动作和运镜")
    require(digest(video)==manifest["sha256"],"示范换版，重新复看")
    info=metadata(video)
    require(ratio==manifest["ratio"] and (info["width"],info["height"])==SIZES[ratio],"示范构图不符")
    require(not info["audio"] and info["fps"]==24 and info["frames"]==manifest["seconds"]*24
            and manifest["seconds"]==clip["beats"][-1]["end"],"请绑定同长度的静音 24 fps 示范")
    require(0<=manifest["active"][0]<manifest["active"][1]<=info["frames"] and
            len(manifest["source_frames"])==info["frames"],"示范时间轴无效")
    if manifest.get("ambiguous") or manifest.get("blanks"):
        require(str(manifest.get("gap_review") or "").strip(),"歧义帧或空白帧需要补复核意见")
    return info


def bind(episode,rows,target):
    episode=Path(episode).resolve();target=Path(target).resolve()
    require(episode.parent==target.parent and target.suffix==".json" and not target.exists(),"原工程旁另存新 JSON")
    raw=load_plan(episode);resolved=read_episode(episode)
    require(rows and resolved.get("locale","").startswith("en"),"自动绑定用于本地化英文工程")
    require(not raw.get("production",{}).get("remake"),"已锁定的改编工程请在草稿登记 motion 和 video_ref 后重编")
    clips={c["id"]:c for c in raw["clips"]};seen=set()
    for row in rows:
        cid=row["id"]
        require(cid in clips and cid not in seen,"片段重复或不存在")
        seen.add(cid);clip=clips[cid]
        require(clip.get("mode","new")=="new" and not clip.get("match") and clip.get("join")!="action"
                and not clip.get("source") and not clip.get("copy_audio"),"不要覆盖接片、原声或已有动作绑定")
        video=Path(row["video"]).resolve();m=load_plan(row["manifest"])
        validate_reference(video,m,clip,resolved["ratio"],row.get("allow_source_pixels") is True)
        require(video.is_relative_to(episode.parent),"示范须放在本剧目录")
        key="Motion_"+cid
        require(key not in resolved.get("assets",{}) and key not in raw.get("assets",{}),"示范资产已存在")
        raw.setdefault("assets",{})[key]=dict(role="video",path=video.relative_to(episode.parent).as_posix())
        who=row.get("subjects",{})
        require(who and (m["mode"]=="clip" or set(who)==set(m["tracks"])),"每条轨迹都要绑定角色")
        lines=[]
        for index,tid in enumerate(m.get("tracks") or who):
            role=who[tid]
            require(role in clip.get("refs",[]) and resolved["assets"][role]["role"] in ("character","face"),"绑定到本拍的人物参考")
            if m["mode"]=="skeleton":
                colors=["cyan","amber","violet","green","blue-gray","rose"]
                lines.append(f"The {colors[index]} {tid.rstrip('0123456789')} motion belongs to {role}.")
            else:
                lines.append(f"Transfer the {words(tid,'原片人物描述')} movement to {role}.")
        a,b=m["active"]
        detail="Use the diagram only as a movement and framing guide. Render the performers, never the lines." if m["mode"]=="skeleton" else "Use only the source motion and timing. Replace cast, costume and location with the references."
        if a or b<m["seconds"]*24:
            detail+=f" Play the action from {a/24:.3f} to {b/24:.3f} seconds. Continue breathing naturally outside these marks."
        clip.update(mode="motion",source=key,start=assert_english(" ".join(filter(None,[clip.get("start"),detail,*lines,row.get("timing")]))))
    import json
    with target.open("x",encoding="utf8") as dest:json.dump(raw,dest,ensure_ascii=False,indent=2)
    try:
        items=compile_plan(read_episode(target),target.parent)
        for item in items:
            if item["id"] in seen:
                require(item["files"][0]["tag"]=="@Video1","附件次序错误")
    except Exception:
        target.unlink()
        raise
    return dict(episode=str(target),bound=sorted(seen),submitted=False)
