"""Muse 漫剧导演。plan 和默认预览离线执行，只有显式 --submit 才进入 Super Muse。"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from board import dialogue_text, document, link
from fieldspec import fields, load_plan
from ledger import asset_report, reminders, timeline, write_ledger
from story import MODES, SIZES, compile_plan, drawing, read_episode, require


def missing(files):
    return [f["path"] for f in files if not Path(f["path"]).is_file()]


def cell(text):
    return text.replace("|", r"\|").replace("\n", "<br>")


def board(plan, clips, folder):
    total = sum(c["duration"] for c in clips)
    lines = [f"# {plan['title']}", "",
             f"{plan['ratio']}　·　{len(clips)} 段　·　计划生成 {total} 秒（剪辑前）",
             "", " ".join(filter(None, (plan.get("style_prompt"), plan.get("look")))), ""]
    base = 0
    for c in clips:
        clip = c["clip"]
        cid = c["id"]
        lines += [f"## {cid}　{MODES[c['mode']]}　{base}–{base + c['duration']} 秒", "",
                  clip.get("goal", ""), ""]
        case=c["design"].get("casebook")
        if case:
            row=case["selected"]
            method=(f" · {row['label']} · 第 {row['beat']} 拍" if row else "")
            lines += [f"[导演案例](导演案例.md){method}　{case['status']}",""]
        if c["files"]:
            lines += ["|附件|标记|用途名称|文件|状态|", "|---|---|---|---|---|"]
            for f in c["files"]:
                path = Path(f["path"])
                status = "已找到" if path.is_file() else "**待准备**"
                tag = ("上一段视频" if c["mode"] in ("continue", "cut") and f["index"] == 1 else f["tag"])
                label = cell(path.name)
                file_link = f"[{label}]({link(path, folder)})" if path.is_file() else label
                lines.append(f"|{f['index']}|{tag}|{cell(f['name'])}|{file_link}|{status}|")
            lines.append("")
        lines += ["|段内秒数|画面与表演|机位与运镜|对白与声音|", "|---|---|---|---|"]
        for beat, (start, end), view_info in zip(clip["beats"], c["times"], c["design"]["beats"]):
            key = f"〔{beat['frame']}〕" if "frame" in beat else ""
            view = ("切镜 · " if beat.get("cut") else "") + key + beat["shot"]
            sound = ""
            if "line" in beat:
                sound = dialogue_text(beat) + " "
                if beat.get("zh"):
                    sound += "对译 " + beat["zh"] + " "
            details = "".join(f"<br>**{cell(k)}**　{cell(v)}" for k, v in view_info["labels"])
            lines.append(f"|{start:g}–{end:g}|{cell(view)}{details}|{cell(beat.get('camera', ''))}|{cell(sound + beat.get('fx', ''))}|")
        lines += [""]
        if c["design"]["staging"]:
            lines.append("- **开场站位**　" + "".join(c["design"]["staging"]))
        for obj, current in c["design"]["enter"].items():
            lines.append(f"- **{obj}**　{current} → {c['design']['leave'][obj]}")
        for field, label in [("start", "开场"), ("end_frame", "尾帧"), ("sound", "声音"),
                             ("copy_audio", "原声"), ("check", "验收")]:
            if clip.get(field):
                lines.append(f"- **{label}**　{clip[field]}")
        lines.extend(f"- **提醒**　{warning}" for warning in c["warnings"])
        lines += ["", f"[视频提示词]({cid}.txt)　·　[发往 Super Muse 的完整指令]({cid}.muse.txt)", ""]
        base += c["duration"]
    return "\n".join(lines)


def export(plan, clips, root, target, report=None):
    # 导出目录一次生成，避免覆盖旧分镜、手工修改和已通过的素材。
    designs = {name: drawing(plan, name, root) for name, a in plan.get("assets", {}).items()
               if a.get("draw")}
    report = report or asset_report(plan, clips, root)
    schedule = timeline(clips)
    target.mkdir(parents=True, exist_ok=False)
    write_ledger(target, report, schedule)
    if any("casebook" in c["design"] for c in clips):
        from case_direction import export as export_cases
        export_cases(target,clips)
    (target / "分镜.md").write_text(board(plan, clips, target.resolve()), encoding="utf-8")
    (target / "分镜.html").write_text(document(plan, clips, target.resolve(), report, schedule), encoding="utf-8")
    for c in clips:
        for key, suffix in [("prompt", ".txt"), ("request", ".muse.txt")]:
            (target / (c["id"] + suffix)).write_text(c[key], encoding="utf-8")
    for index, image in enumerate(designs.values(), 1):
        if image.get("directed_image"):
            image["request_file"] = f"image.{index:03d}.muse.txt"
            (target / image["request_file"]).write_text(image["request"], encoding="utf-8")
    manifest = dict(title=plan["title"], images=designs, videos=clips)
    if plan.get("locale","").startswith("en") or plan.get("language")=="en":
        import rehearsal35
        manifest["rehearsal"]=rehearsal35.export(plan, clips, target)
    if plan.get("production",{}).get("storyboards")=="auto":
        import cinema
        manifest["storyboards"]=cinema.report(plan,clips,designs,target.resolve(),root)
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def cli_path(given):
    if given:
        path = Path(given).expanduser().resolve()
        require(path.is_file() and path.name == "muse_media.py", "--muse 应指向可信的 muse_media.py")
        return path
    here = Path(__file__).resolve()
    codex = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    bases = [Path.home() / ".agents" / "skills" / "muse-media", codex / "skills" / "muse-media"]
    if here.parents[2].name == "skills" and here.parents[2].parent.name not in {".agents", ".codex"}:
        bases.insert(0, here.parents[3])
    for base in bases:
        path = base / "scripts" / "muse_media.py"
        if path.is_file():
            return path.resolve()
    raise ValueError("未找到 Super Muse。请用 --muse 指向已安装的 muse_media.py")


def reference_checks(item, prepared):
    notes = []
    if not prepared:
        return notes
    if not shutil.which("ffprobe"):
        return ["未找到 ffprobe，仅完成类型和文件限制检查。"]
    for raw, attachment in zip(item["files"], prepared):
        p = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                            "-show_streams", "-show_format", "-of", "json", attachment.path],
                           capture_output=True, encoding="utf-8", errors="replace", timeout=30)
        name = raw["name"]
        require(not p.returncode, f"素材无法读取：{name}，请检查文件或转换为常用格式")
        data = json.loads(p.stdout)
        tracks = data.get("streams", [])
        video = next((s for s in tracks if s.get("codec_type") == "video"
                      and not s.get("disposition", {}).get("attached_pic")), None)
        audio = any(s.get("codec_type") == "audio" for s in tracks)
        if attachment.kind == "audio":
            require(audio, f"音频素材没有音轨：{name}")
            length = float(data.get("format", {}).get("duration") or 0)
            if item.get("clip", {}).get("copy_audio") != name and not 10 <= length <= 12:
                notes.append(f"{name} 声样为 {length:g} 秒，建议检查是否干净独立，官方推荐约 10–12 秒")
            continue
        require(video, f"素材没有画面：{name}")
        if attachment.kind != "video":
            continue
        if item["clip"].get("copy_audio") == name:
            require(audio, f"{name} 没有音轨，无法按要求复制原声")
        length = float(video.get("duration") or data["format"].get("duration") or 0)
        if item["mode"] == "previs" and abs(length - item["duration"]) > .5:
            notes.append(f"预演 {length:g} 秒与目标 {item['duration']} 秒不同，动作时点可能偏移")
        if not 4 <= length <= 30 or video.get("avg_frame_rate") != "24/1":
            notes.append(f"{name} 时长或帧率偏离官方 API 的 4–30 秒和 24 fps，网页行为需核对")
        if (video["width"], video["height"]) != SIZES[item["ratio"]]:
            notes.append(f"{name} 与目标 {item['ratio']} 的标准尺寸不同，检查裁切与走位")
        if any(s.get("rotation") for s in video.get("side_data_list", [])):
            notes.append(f"{name} 带旋转元数据，检查方向")
    return notes


def preflight(item, cli, stage, kind):
    files = item["files"]
    absent = missing(files)
    require(not absent, "缺素材：" + "、".join(absent))
    sys.path.insert(0, str(cli.parent))
    try:
        from lib.media_utils import prepare_references, build_video_prompt
        prepared = prepare_references([f["path"] for f in files], str(stage))
        require([p.kind for p in prepared] == [f["kind"].lower() for f in files],
                "素材内容与声明的图、视频或音频类型不符")
        if kind == "video":
            actual = build_video_prompt(item["request"], kinds=[p.kind for p in prepared], mode="directed")
            require(actual == item["request"], "此版 Super Muse 未支持 directed 原文模式，停止提交")
        elif item.get("directed_image"):
            from image_channel import check_driver
            from en_prompt import assert_english
            check_driver(cli)
            assert_english(item["request"])
    finally:
        sys.path.pop(0)
    return [p.path for p in prepared], reference_checks(item, prepared)


def invoke(cli, item, kind, output, profile):
    """同步调用现有 CLI，一次只提交一个选定镜头或一个素材。"""
    require(not output.exists(), f"目标已存在，换新路径保留原片：{output}")
    require(output.suffix.lower() in ({".mp4", ".mov", ".webm"} if kind == "video"
                                     else {".png", ".jpg", ".jpeg", ".webp"}), "请指定匹配媒体类型的输出扩展名")
    with tempfile.TemporaryDirectory(prefix="muse-director-") as tmp:
        stage = Path(tmp)
        paths, notes = preflight(item, cli, stage, kind)
        prompt_file = stage / "request.txt"
        prompt_file.write_text(item["request"], encoding="utf-8")
        output.parent.mkdir(parents=True, exist_ok=True)
        cmd = [sys.executable, "-X", "utf8", "-B", str(cli), kind,
               "--prompt-file", str(prompt_file), "--output", str(output)]
        if kind == "video":
            cmd += ["--mode", "directed"]
        elif item.get("directed_image"):
            cmd[4:6] = [str(Path(__file__).with_name("image_channel.py")), "--submit", str(cli)]
        else:
            cmd += ["--ratio", item["ratio"], "--no-clean"]
        for path in paths:
            cmd += ["--ref", path]
        if profile:
            cmd += ["--profile", profile]
        for note in notes:
            print(note, file=sys.stderr)
        # 并发开同一输出时，只允许先取得锁的进程调用生成接口。
        lock = output.with_name(output.name + ".submitting")
        try:
            guard = lock.open("x", encoding="utf-8")
        except FileExistsError as exc:
            raise ValueError(f"该目标已有提交标记，先核对是否仍在运行：{lock}") from exc
        try:
            with guard:
                guard.write(f"pid={os.getpid()}\n")
                guard.flush()
                require(not output.exists(), f"目标已存在：{output}")
                result = subprocess.run(cmd, stdout=subprocess.PIPE, encoding="utf-8")
        finally:
            lock.unlink(missing_ok=True)
    try:
        response = json.loads(result.stdout)
    except ValueError as exc:
        raise ValueError("未收到有效 Super Muse 结果。先核对任务和输出，避免重复提交。") from exc
    require(isinstance(response, dict), "Super Muse 结果格式异常，请核实任务状态")
    if result.returncode or not response.get("ok"):
        raise ValueError(f"{response.get('error_code', 'MUSE_ERROR')} {response.get('error', '生成失败')}")
    path = Path(response.get("path") or "").resolve()
    require(path == output and path.is_file() and path.stat().st_size > 0,
            "Super Muse 未留下预期文件，请核对任务记录，不要直接重试")
    return dict(path=str(path), bytes=path.stat().st_size, model_confirmed=False, warnings=notes,
                review="待检查内容、时长、声画和实际模型记录")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    p = subs.add_parser("plan", help="离线检查全部片段并可选导出分镜包")
    p.add_argument("plan", type=Path)
    p.add_argument("--out", type=Path, help="新建分镜目录")
    p.add_argument("--strict", action="store_true", help="缺少任一成片参考文件时返回失败")
    p.add_argument("--baseline", type=Path, help="与已审核版分镜目录里的 assets.json 比对")
    p = subs.add_parser("place", help="读取分镜页导出的站位，另存计划副本")
    p.add_argument("plan", type=Path)
    p.add_argument("stage", type=Path)
    p.add_argument("--out", required=True, type=Path)
    for kind, label in [("image", "生图素材名"), ("video", "片段编号")]:
        p = subs.add_parser(kind, help=f"按{label}预览，--submit 才实际调用", allow_abbrev=False)
        p.add_argument("plan", type=Path)
        p.add_argument("name", help=label)
        operation = p.add_mutually_exclusive_group()
        operation.add_argument("--submit", action="store_true", help="调用 Super Muse，会上传指定素材并使用额度")
        operation.add_argument("--check", action="store_true", help="离线验证素材、驱动和提示词，不提交")
        p.add_argument("--greenlight", action="store_true", help="按集转绘只在用户明确要求开拍后与 --submit 合用")
        p.add_argument("--muse", help="本机 Super Muse 的 muse_media.py 路径")
        p.add_argument("--profile", help="有明确指定时传入 Super Muse 账号名")
        if kind == "video":
            p.add_argument("--out", type=Path, help="实际生成时须给新视频文件路径")
    args = parser.parse_args(argv)
    plan = read_episode(args.plan)
    root = args.plan.resolve().parent
    clips = compile_plan(plan, root)
    if args.action == "place":
        require(args.out.resolve().parent == root and args.out.suffix.lower() == ".json",
                "请在原计划所在目录另存 JSON，保留共享设定和素材的相对路径")
        patch = load_plan(args.stage)
        fields(patch, "id stage", "站位")
        src = next((c for c in plan["clips"] if c["id"] == patch.get("id")), None)
        require(src and src.get("stage"), "找不到对应片段的原始站位")
        stage = patch.get("stage")
        require(isinstance(stage, dict) and stage.keys() == src["stage"].keys(), "站位名单与原片段不一致")
        src["stage"] = stage
        compile_plan(plan, root)
        raw = load_plan(args.plan)
        next(c for c in raw["clips"] if c["id"] == src["id"])["stage"] = stage
        with args.out.open("x", encoding="utf-8") as output:
            json.dump(raw, output, ensure_ascii=False, indent=2)
        return dict(submitted=False, saved=str(args.out.resolve()), clip=src["id"],
                    check="核对地标、视线和后续机位。预演模式需同步修改三维轨道。")
    if args.action == "plan":
        absent = sorted({p for c in clips for p in missing(c["files"])})
        report = asset_report(plan, clips, root, args.baseline)
        changed = reminders(report)
        for c in clips:
            c["warnings"].extend(f"{item} 已改变，复核视觉连续性" for item in report["context_changes"])
        for name, status in changed.items():
            for c in clips:
                if c["id"] in report["assets"][name]["clips"]:
                    c["warnings"].append(f"{name} · {status}")
        if args.strict:
            require(not absent, "缺素材：" + "、".join(absent))
            differences = list(changed) + report["context_changes"] + report["removed"]
            require(not differences, "素材有变动，请先复核：" + "、".join(differences))
        if args.out:
            export(plan, clips, root, args.out, report)
        from case_direction import report as case_report
        return dict(submitted=False, cases=case_report(clips), title=plan["title"], missing=absent, changed=changed,
                    context_changes=report["context_changes"], removed=report["removed"],
                    closing=clips[-1]["design"]["closing"],
                    board=str(args.out.resolve() / "分镜.md") if args.out else None,
                    preview=str(args.out.resolve() / "分镜.html") if args.out else None,
                    seconds=sum(c["duration"] for c in clips),
                    clips=[{k: c[k] for k in ("id", "mode", "duration", "warnings")} for c in clips])
    if args.action == "image":
        item = drawing(plan, args.name, root)
        output = Path(item["path"])
        item["request"] = item["prompt"]
    else:
        item = next((c for c in clips if c["id"] == args.name), None)
        require(item, f"找不到片段 {args.name}")
        output = args.out.resolve() if args.out else None
    if not args.submit:
        if args.check:
            cli = cli_path(args.muse)
            with tempfile.TemporaryDirectory(prefix="muse-check-") as tmp:
                _, notes = preflight(item, cli, Path(tmp), args.action)
            item.setdefault("warnings", []).extend(notes)
            item["checked_with"] = str(cli)
        return dict(submitted=False, output=str(output) if output else None,
                    missing=missing(item["files"]), **item)
    require(output, "提交视频时请用 --out 指定新视频路径")
    if args.action=="video" and item["clip"].get("join")=="action":
        require(item["clip"].get("match"), "连续动作需先绑定审核尾帧")
    production = plan.get("production", {})
    if production.get("remake",{}).get("policy")=="one-to-one":
        require(args.greenlight, "按集转绘默认待开拍，收到开拍指令后才可显式启用 --greenlight")
    if "route" in production:
        from release import metadata
        from remake import plan_remake
        metadata(plan, clips)
        if production["route"] == "A":
            require(production["remake"].get("rights")!="pending","片源状态待核实，仅出离线稿")
            plan_remake(production, clips)
    result = invoke(cli_path(args.muse), item, args.action, output, args.profile)
    return dict(submitted=True, name=args.name, **result)


if __name__ == "__main__":
    try:
        print(json.dumps(dict(ok=True, **main()), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.SubprocessError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(1)
