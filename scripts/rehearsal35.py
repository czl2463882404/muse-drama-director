"""英语拍摄排练，报告只描述指令和附件，不推断画面已通过。"""
import json
from pathlib import Path
from speech import estimate
from fieldspec import require


def join(previous, item):
    c = item["clip"]
    if c.get("match"):
        return "已绑定实帧"
    if item["mode"] != "new":
        return item["mode"]
    if not previous:
        return "开场"
    if c.get("wardrobe_change") or c.get("scene") != previous["clip"].get("scene"):
        return "换装或换场，独立首帧"
    return {"action":"待绑定审核尾帧", "reverse":"反打，核对视线和轴线",
            "jump":"时间跳跃，独立首帧"}.get(c.get("join"), "独立首帧，核对接点")


def validate(plan, clips):
    voices = {}
    for item in clips:
        c = item["clip"]
        require(not (c.get("match") and c.get("join") in ("jump","reverse")),
                "反打和时间跳跃不能继承实帧")
        for b in c["beats"]:
            if not b.get("voice"):
                continue
            name = b["speaker"]
            v = b["voice"]
            profile = plan["assets"][name].get("speech",{})
            require(profile.get("voice",v)==v and voices.setdefault(name,v)==v,
                    name+" 跨段声样冲突，检查角色绑定")


def export(plan, clips, target):
    rows, issues, previous = [], [], None
    lines = ["# 开拍前排练", "声样仅核对文件。实拍音色、表演和道具外形待复核。"]
    for item in clips:
        c, cid = item["clip"], item["id"]
        route = join(previous,item)
        lines.append(f"\n## {cid} · {route}")
        files = {f["name"]:Path(f["path"]) for f in item["files"]}
        for name in c.get("refs",[]):
            key = c.get("wardrobe",{}).get(name,name)
            asset = plan["assets"][key]
            if asset.get("anchors"):
                lines.append(f"- {key} 核对 {asset['anchors']}")
            elif asset["role"]=="prop" and asset.get("draw")!=asset.get("desc"):
                issues.append(f"{cid} {key} 核对道具结构，缺 anchors")
        for n,(b,(a,z)) in enumerate(zip(c["beats"],item["times"]),1):
            row = dict(clip=cid,beat=n,start=a,end=z,join=route,
                       protect=[b[k] for k in ("fx","hold_reason") if b.get(k)])
            label = f"{cid} 第{n}拍"
            msg = f"- {a:g}–{z:g} 秒"
            if "line" in b:
                seconds = estimate(b)["seconds"]
                spare = round(z-a-seconds,3)
                v = b.get("voice")
                status = ("无声样" if not v else "声样已备" if v in files and files[v].is_file() else "缺声样文件")
                row.update(speaker=b["speaker"],voice=v,status=status,spare=spare,
                           seconds=seconds,offscreen=b.get("offscreen",False))
                msg += f" {b['speaker']} · {status} · 预计发声含停顿 {seconds:g} 秒 · 余量 {spare:g} 秒"
                if spare<0:
                    issues.append(label+" 对白超时")
                elif spare>=2 and not row["protect"]:
                    issues.append(label+" 核对表演留白，勿直接删减")
            if row["protect"]:
                msg += " · 保留 "+" / ".join(row["protect"])
            lines.append(msg)
            rows.append(row)
        previous=item
    lines.extend(["\n## 复核项"]+["- "+x for x in issues])
    data=dict(beats=rows,review=issues)
    (target/"排练单.md").write_text("\n".join(lines),encoding="utf8")
    (target/"rehearsal.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
    return data
