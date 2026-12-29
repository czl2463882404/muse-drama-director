"""按集转绘离线入口。先拆片，导演完成读片和改编后再封装，不连接媒体服务。"""
from argparse import ArgumentParser
from pathlib import Path
import json
import subprocess
import tempfile

from adaptation import identifier, inside
from fieldspec import load_plan, require
from ledger import fingerprint
from sourcepack import ingest, save


def extract(video, project, series, episode=1, **options):
    require(not project.exists(),"新剧新集请使用独立的新工程目录")
    identifier(series)
    project.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=project.parent) as td:
        stage=Path(td)/"project"
        result=ingest(video,stage/"原片",episode=episode,**options)
        data=load_plan(stage/"原片"/"source.json")
        (stage/"media"/series).mkdir(parents=True)
        save(stage/"intake.json",dict(series=series,episode=episode,
             source=data["name"],seconds=data["seconds"],sha256=data["sha256"],
             evidence="原片/source.json",evidence_hash=fingerprint(data)))
        stage.rename(project)
    return result


def bind(project):
    """将原片与导演确认的场次绑定到新稿。核对改编，保留旧版。"""
    import story
    intake=load_plan(project/"intake.json")
    source=load_plan(inside(project,intake["evidence"]))
    require(intake["evidence_hash"]==fingerprint(source),"原片证据已变更，请复核")
    decisions=load_plan(project/"decisions.json")
    require(set(decisions)<=set("scenes cast speakers excluded".split()),"原剧确认稿含非审读字段")
    original=dict(**intake,**decisions)
    draft=load_plan(project/"draft.json")
    require(isinstance(draft,dict) and isinstance(draft.get("production"),dict), "draft.json 缺 production")
    require(isinstance(draft["production"].get("remake"),dict), "draft.json 缺 remake")
    production=draft["production"]
    # 仅在按集新编时补默认值，已保存计划按原附件顺序重编。
    production.setdefault("storyboards","auto")
    if production.get("compiler") == "4.4":
        draft.setdefault("locale","en-US")
        draft.setdefault("ratio","9:16")
    shared=load_plan(inside(project,draft["bible"])) if "bible" in draft else {}
    if not any(k in draft or k in shared for k in ("look","style_prompt")):
        production.setdefault("style","live")
    require(draft.get("locale","").startswith("en-"),"目标剧应指定英文地区")
    for key in ("bible","inherit"):
        if key in draft:
            inside(project,draft[key])
    require(production["route"]=="A" and production["episode"]==original["episode"],"目标集号或路线不符")
    m=production["remake"]
    m.setdefault("rights","pending")
    digest=fingerprint(original)
    record=project/("original-"+digest[:12]+".json")
    m.update(policy="one-to-one",source=original["source"],source_seconds=original["seconds"],
             episode=original["episode"],record=record.name,record_hash=digest)
    if record.exists():
        require(fingerprint(load_plan(record))==digest,"原剧记录与文件名不符")
    else:
        save(record,original)
    # 不覆盖用户的已审稿。失败不占用正式输出文件名。
    with tempfile.NamedTemporaryFile(dir=project,suffix=".json",delete=False,mode="w",encoding="utf8") as f:
        json.dump(draft,f,ensure_ascii=False,indent=2)
        tmp=Path(f.name)
    try:
        plan=story.read_episode(tmp)
        story.compile_plan(plan,project)
        name="episode.json"
        path=project/name
        if path.exists() and load_plan(path)!=draft:
            path=project/("episode-"+fingerprint(draft)[:12]+".json")
        if path.exists():
            require(load_plan(path)==draft,"输出文件冲突")
        else:
            tmp.rename(path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def finish(project,out):
    import release
    require(not out.exists(),"输出目录已存在，请为新稿使用新位置")
    path=bind(project.resolve())
    info=release.build(path,out)
    return dict(**info,episode=str(path),submitted=False,state="待开拍")


def main(argv=None):
    parser=ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("extract",help="提取一集视频的本地证据")
    p.add_argument("video",type=Path)
    p.add_argument("--project",type=Path,required=True)
    p.add_argument("--series",required=True)
    p.add_argument("--episode",type=int,default=1)
    p.add_argument("--srt",type=Path)
    p.add_argument("--ocr",action="store_true")
    p.add_argument("--model",type=Path)
    p.add_argument("--backend",choices=["ffmpeg","adaptive","bcc","compare"],default="ffmpeg")
    p.add_argument("--bcc",type=Path)
    p.add_argument("--interval",type=float,default=1.5)
    p.add_argument("--threshold",type=float,default=.22)
    p=sub.add_parser("finish",help="核对逐场改编，生成待开拍包")
    p.add_argument("project",type=Path)
    p.add_argument("--out",type=Path,required=True)
    opts=vars(parser.parse_args(argv))
    fn=extract if opts.pop("action")=="extract" else finish
    try:
        return fn(**opts)
    except (ValueError,TypeError,KeyError,OSError,ImportError,subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    print(json.dumps(main(),ensure_ascii=False,indent=2))
