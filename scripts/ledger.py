"""离线制作清单、素材变更追踪与排练台词时间表。"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path

from fieldspec import load_plan, require
from design import reading_time


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def asset_report(plan, clips, root, baseline=None):
    previous = {}
    if baseline:
        previous = load_plan(baseline)
        require(isinstance(previous, dict) and previous.get("format") == "muse-assets-1"
                and isinstance(previous.get("assets"), dict), "对照文件应为上一版 assets.json")
    old = previous.get("assets", {})
    assets = plan.get("assets", {})
    rows, hashes = {}, {}
    used = defaultdict(list)

    def add_usage(name, cid):
        if cid not in used[name]:
            used[name].append(cid)
            for dep in assets[name].get("from", []):
                add_usage(dep, cid)

    for c in clips:
        for f in c["files"]:
            add_usage(f["name"], c["id"])
        for n in c["clip"].get("refs", []):
            add_usage(n, c["id"])
        for n, state in c["design"]["enter"].items():
            selected = plan["states"][n]["variants"][state].get("ref")
            if selected:
                add_usage(selected, c["id"])

    def visit(k):
        if k in rows:
            return rows[k]
        a = assets[k]
        deps = a.get("from", [])
        parents = [visit(d) for d in deps]
        path = (root / Path(a["path"]).expanduser()).resolve() if "path" in a else None
        exists = path is not None and path.is_file()
        if exists and path not in hashes:
            hashes[path] = file_hash(path)
        source = hashes.get(path)
        spec = {n: value for n, value in a.items() if n != "path"}
        if "draw" in a:
            spec["look"] = plan.get("look")
            spec["ratio"] = a.get("ratio", plan["ratio"])
            for key in ("style_prompt", "locale", "language"):
                if key in plan:
                    spec[key] = plan[key]
        recipe = fingerprint([spec, [r["identity"] for r in parents]])
        prior = old.get(k, {})
        require(isinstance(prior, dict), f"旧版素材记录无效：{k}")
        status = "文字设定" if not path else ("已找到" if exists else "待准备")
        if prior:
            if prior.get("sha256") != source:
                status = "文件已换版" if source else "上游缺失"
            elif prior.get("recipe") != recipe:
                status = "需复核派生图" if "draw" in a else "需复核设定"
        if exists and any(parent["status"] in {"待准备", "上游缺失"} for parent in parents):
            status = "上游缺失"
        result = dict(role=a["role"], path=a.get("path"), status=status, depends=deps,
                      clips=used[k], sha256=source, recipe=recipe, identity=fingerprint([source, recipe]))
        rows[k] = result
        return result

    for k in assets:
        visit(k)
    context = {k: fingerprint(plan.get(k)) for k in ("look", "ratio", "states", "effects")}
    previous_context = previous.get("context", {})
    require(isinstance(previous_context, dict), "素材清单 context 无效")
    labels = {"look": "全局画风", "ratio": "画幅", "states": "状态设定", "effects": "招式设定"}
    for key, label in (("style_prompt", "视觉导演"), ("locale", "地区语言"), ("language", "语言")):
        if key in plan or key in previous_context:
            labels[key] = label
            context[key] = fingerprint(plan.get(key))
            if baseline:
                previous_context.setdefault(key, fingerprint(None))
    changes={c["id"]: {k:c["clip"][k] for k in ("wardrobe","match") if k in c["clip"]}
             for c in clips if {"wardrobe","match"}.intersection(c["clip"])}
    if changes or "takes" in previous_context:
        context["takes"]=fingerprint(changes)
        labels["takes"]="服装与实帧接点"
        if baseline:
            previous_context.setdefault("takes",fingerprint({}))
    applied={c["id"]:[c["design"]["casebook"]["selected"]["beat"], c["design"]["casebook"]["cue"]]
             for c in clips if c.get("design",{}).get("casebook",{}).get("applied")}
    if applied or "casebook" in previous_context:
        labels["casebook"]="案例调度"
        context["casebook"]=fingerprint(applied)
        if baseline:
            previous_context.setdefault("casebook",fingerprint({}))
    changed = [labels[k] for k, value in context.items()
               if k in previous_context and previous_context[k] != value]
    return dict(format="muse-assets-1", title=plan["title"], assets=rows,
                context=context, context_changes=changed,
                removed=sorted(set(old) - set(rows)))


def reminders(report):
    return {k: r["status"] for k, r in report["assets"].items()
            if r["status"] in ("需复核派生图", "需复核设定", "文件已换版", "上游缺失")}


def timeline(clips):
    result = dict(dialogue=[], changes=[], post=[], closing=clips[-1]["design"]["closing"])
    base = 0
    for clip in clips:
        ident = clip["id"]
        design = clip["design"]
        for change in design["changes"]:
            result["changes"].append(dict(clip=ident, absolute=base + change["time"], **change))
        for b, (left, right), view in zip(clip["clip"]["beats"], clip["times"], design["beats"]):
            timing = dict(clip=ident, start=base+left, end=base+right)
            if "line" in b:
                row = dict(**timing, speaker=b["speaker"], text=b["line"],
                           offscreen=b.get("offscreen", False), estimated=reading_time(b["line"]))
                if clip.get("locale", "").startswith("en"):
                    from speech import estimate
                    stats = estimate(b)
                    row["estimated"] = stats["seconds"]
                    row.update({k: stats[k] for k in ("words", "wpm", "pause")})
                    row.update({k: b[k] for k in ("accent", "zh") if k in b})
                result["dialogue"].append(row)
            for label, s in view["labels"]:
                if label.startswith(("后期", "剪辑")):
                    result["post"].append(dict(**timing, label=label, text=s))
        base += clip["duration"]
    return result


def timecode(t):
    total = int(round(t * 1000))
    hours, ms = divmod(total, 3600000)
    minutes, ms = divmod(ms, 60000)
    seconds, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}"


def write_ledger(folder, report, schedule):
    def save(name, obj):
        (folder / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    save("assets.json", report)
    save("timeline.json", schedule)
    if schedule["closing"]:
        save("next-opening.json", {"opening": schedule["closing"]})
    if schedule["dialogue"]:
        blocks = []
        for n, row in enumerate(schedule["dialogue"], 1):
            blocks.append(f"{n}\n{timecode(row['start'])} --> {timecode(row['end'])}\n"
                          f"{row['speaker']}　{row['text']}\n")
        (folder / "排练时间.srt").write_text("\n".join(blocks), encoding="utf-8-sig")
