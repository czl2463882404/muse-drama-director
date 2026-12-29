"""将本地导演 ZIP 安装到指定 muse-media，保留旧目录。只改子技能。"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile

NAME="muse-drama-director"


def install(root,package,rollback=None):
    root=root.resolve(strict=True)
    if not (root/"scripts/muse_media.py").is_file() or not (root/"SKILL.md").is_file():
        raise ValueError("目标必须是含 scripts/muse_media.py 的 muse-media 根目录")
    parent=root/"skills"
    parent.mkdir(exist_ok=True)
    target=parent/NAME
    if parent.resolve()!=parent or target.resolve()!=target or (target.exists() and not (target/"SKILL.md").is_file()):
        raise ValueError("子目录为重定向或不是有效技能，停止安装")
    with tempfile.TemporaryDirectory(dir=root.parent,prefix="director-stage-") as tmp:
        staged=Path(tmp)/NAME
        if rollback:
            old=rollback.resolve(strict=True)
            directory=root.parent/"director-backups"
            if (old.name!=NAME or old.parent.parent!=directory or
                not (old/"SKILL.md").is_file() or not (old/"scripts/director.py").is_file()):
                raise ValueError("回滚路径应为此驱动旁的 director-backups/批次/muse-drama-director")
            import shutil
            shutil.copytree(old,staged,symlinks=True)
        else:
            archive=package.resolve(strict=True)
            expected=archive.with_suffix(".zip.sha256").read_text("ascii").split()[0]
            if hashlib.sha256(archive.read_bytes()).hexdigest()!=expected:
                raise ValueError("安装包校验失败")
            with zipfile.ZipFile(archive) as z:
                for entry in z.infolist():
                    p=Path(entry.filename)
                    if (not p.parts or p.parts[0]!=NAME or ".." in p.parts or ":" in entry.filename or
                            (Path(tmp)/p).resolve().is_relative_to(Path(tmp)/NAME) is False):
                        raise ValueError("安装包路径异常")
                z.extractall(tmp)
        if "name: muse-drama-director" not in (staged/"SKILL.md").read_text("utf8"):
            raise ValueError("技能名不符")
        subprocess.run([sys.executable,"-B","-X","utf8","scripts/director.py","plan",
                        "assets/v35/episode.json","--out",str(Path(tmp)/"preview")],
                       cwd=staged,check=True,stdout=subprocess.DEVNULL)
        if (staged/"assets/v44/episode.json").is_file():
            subprocess.run([sys.executable,"-B","-X","utf8","scripts/director.py","plan",
                            "assets/v44/episode.json","--out",str(Path(tmp)/"new")],
                           cwd=staged,check=True,stdout=subprocess.DEVNULL)
        saved=None
        if target.exists():
            keep=root.parent/"director-backups"/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
            keep.mkdir(parents=True,exist_ok=False)
            saved=keep/NAME
            target.rename(saved)
        try:
            staged.rename(target)
        except Exception:
            if saved and not target.exists():
                saved.rename(target)
            raise
        print("生效位置",target)
        print("旧版保留",saved)
        print((target/"SKILL.md").read_text("utf8").splitlines()[2][:60])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--media",type=Path,required=True)
    source=p.add_mutually_exclusive_group()
    source.add_argument("--rollback",type=Path,help="从旧版保留目录还原，当前版本另行备份")
    source.add_argument("--zip",type=Path,default=Path(__file__).with_name(NAME+"-v4.4.0.zip"))
    args=p.parse_args()
    install(args.media,args.zip,args.rollback)
