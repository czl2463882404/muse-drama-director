"""分镜与跨集设定共用的本地字段校验。"""
import json
import re
from pathlib import Path

TAGS = re.compile(r"@(?:image|audio|video)\s*\d+|\[(?:图|视频|音频)\d+\]", re.I)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(items):
    obj = {}
    for k, v in items:
        require(k not in obj, f"JSON 键重复：{k}")
        obj[k] = v
    return obj


def load_plan(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)


def fields(obj, allowed, where):
    require(isinstance(obj, dict), f"{where} 需要 JSON 对象")
    unknown = set(obj) - set(allowed.split())
    require(not unknown, f"{where} 未知字段：{', '.join(sorted(unknown))}")


def words(value, where):
    require(isinstance(value, str) and value.strip(), f"{where} 需要非空字符串")
    require(not TAGS.search(value), f"{where} 不手写媒体编号，请用素材名，脚本自动编号")
    return value.strip()


def optional(obj, keys, where):
    for key in keys.split():
        if key in obj:
            words(obj[key], f"{where}.{key}")


def names(values, where):
    require(isinstance(values, list), f"{where} 需要素材名数组")
    for item in values:
        words(item, where)
    require(len(values) == len(set(values)), f"{where} 有重复素材")
    return values


def lookup(assets, name, roles, where):
    words(name, where)
    require(name in assets, f"{where} 未定义素材「{name}」")
    a = assets[name]
    require(a["role"] in roles, f"{where} 素材「{name}」类型应为 {'/'.join(sorted(roles))}")
    return a




def local_path(value, where):
    words(value, where)
    require(value == value.strip() and "://" not in value and not value.lower().startswith("data:")
            and not value.startswith(("//", "\\\\")), f"{where} 请填本地文件路径")
    return Path(value).expanduser()
