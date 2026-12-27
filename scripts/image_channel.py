"""只在独立子进程适配 Super Muse 图片拼词。保留原驱动的鉴权、附件和执行流程。"""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys

from en_prompt import assert_english
from fieldspec import require


def check_driver(cli):
    from lib import driver
    require(Path(driver.__file__).resolve() == (cli.parent / "lib/driver.py").resolve(),
            "当前导入的 Super Muse 与 --muse 路径不同，请用独立进程重新预检")
    generate = getattr(driver, "generate_with_failover", None)
    runner = getattr(driver, "_PageMediaRunner", None)
    names = getattr(getattr(generate, "__code__", None), "co_names", ())
    require({"build_image_prompt", "_PageMediaRunner", "run"}.issubset(names)
            and callable(getattr(driver, "build_image_prompt", None))
            and callable(getattr(runner, "run", None)), "此版 Super Muse 缺少英文图片指令适配接口，停止提交")
    return driver


@contextmanager
def directed(driver, expected):
    """将图片拼词限定为已预览的请求，在附件上传前复核一次。"""
    assert_english(expected)
    builder = driver.build_image_prompt
    runner = driver._PageMediaRunner
    run = runner.run

    def passthrough(prompt, kinds, ratio, clean_watermark, extra):
        require(prompt == expected and not (ratio or clean_watermark or extra)
                and all(k == "image" for k in kinds), "图片指令或附件已改变，停止提交")
        return prompt

    def checked_run(self, **kwargs):
        require(kwargs.get("prompt") == expected and kwargs.get("expect") == "image",
                "最终图片指令与预览不一致，停止提交")
        return run(self, **kwargs)

    driver.build_image_prompt = passthrough
    runner.run = checked_run
    try:
        yield
    finally:
        driver.build_image_prompt = builder
        runner.run = run


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--submit", action="store_true", required=True)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--prompt-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ref", action="append", default=[])
    parser.add_argument("--profile")
    args = parser.parse_args()
    cli = args.cli.resolve()
    require(cli.name == "muse_media.py" and cli.is_file(), "请指定 Super Muse 的 muse_media.py")
    require(not args.output.exists(), "图片输出文件已存在")
    request = args.prompt_file.read_text(encoding="utf-8").strip()
    sys.path.insert(0, str(cli.parent))
    try:
        import muse_media
        driver = check_driver(cli)
    finally:
        sys.path.pop(0)
    require(Path(muse_media.__file__).resolve() == cli
            and muse_media.generate_with_failover is driver.generate_with_failover,
            "图片驱动与预检不一致，停止提交")
    argv = ["image", "--prompt-file", str(args.prompt_file), "--output", str(args.output), "--no-clean"]
    for path in args.ref:
        argv.extend(["--ref", path])
    if args.profile:
        argv.extend(["--profile", args.profile])
    with directed(driver, request):
        return muse_media.main(argv)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ImportError, AttributeError, ValueError, OSError) as exc:
        print(json.dumps(dict(ok=False, error=str(exc)), ensure_ascii=False))
        sys.exit(1)
