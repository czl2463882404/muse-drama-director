"""离线季预算和本地账本。金额为美元，网页额度独立记录。"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from math import ceil, isfinite, sqrt
from pathlib import Path
import sqlite3

from fieldspec import fields, load_plan, require, words

DEFAULT = Path(__file__).resolve().parents[1] / "assets" / "rates.json"


def number(x, label, *, positive=False, integer=False):
    require(type(x) in (int, float) and isfinite(x) and x >= 0, f"{label} 需非负有限数")
    require(not positive or x > 0, f"{label} 需正数")
    require(not integer or type(x) is int, f"{label} 需整数")
    return x


def durations(clips):
    result = {}
    for clip in clips:
        key = words(clip["id"], "clip.id")
        require(key not in result, "片段编号重复")
        last = 0
        for beat in clip["beats"]:
            t = number(beat["end"], "end")
            require(t > last, "分拍结束时间应严格递增")
            last = t
        require(4 <= last <= 30 and int(last) == last, f"{key} 需 4–30 整秒")
        result[key] = int(last)
    require(result, "没有可估价片段")
    return result


def input_lengths(clips, segments, overrides):
    """显式总时长优先，其次为已选择上传的裁剪区间。"""
    lengths = {}
    ids = {clip["id"] for clip in clips}
    for segment in segments:
        key = segment["clip"]
        require(key in ids, f"未知转绘片段 {key}")
        require(type(segment["video_ref"]) is bool, "video_ref 需布尔值")
        if segment["video_ref"]:
            seconds = number(segment["out"], "out") - number(segment["in"], "in")
            require(seconds > 0, f"{key} 源区间无效")
            lengths[key] = lengths.get(key, 0) + seconds
    for key, seconds in overrides.items():
        require(key in ids, f"未知输入片段 {key}")
        lengths[key] = number(seconds, key, positive=True)
    missing = [c["id"] for c in clips if c.get("source") and c["id"] not in lengths]
    return lengths, missing


def forecast(cost, scenario):
    fields(scenario, "qualified_share rpm_usd views other_net_usd", "scenario")
    views = number(scenario["views"], "views", integer=True)
    share = number(scenario["qualified_share"], "qualified_share")
    require(share <= 1, "qualified_share 应 ≤1")
    per_view = share * number(scenario["rpm_usd"], "rpm_usd") / 1000
    gross = views * per_view + number(scenario["other_net_usd"], "other_net_usd")
    return dict(assumptions=scenario, revenue_usd=round(gross, 2),
                profit_usd=round(gross - cost, 2),
                ad_only_break_even_views=ceil(cost / per_view) if per_view else None,
                ad_only_break_even_multiple=round(cost / (views * per_view), 5)
                if views and per_view else None)


def compare_limits(limits, values, missing):
    fields(limits, " ".join(values), "limits")
    result = {}
    for key, limit in limits.items():
        number(limit, key)
        delta = round(limit - values[key], 8)
        status = "over" if delta < 0 else "incomplete" if missing else "within"
        result[key] = dict(limit=limit, known=round(values[key], 2),
                           remaining=None if missing else round(delta, 2), status=status)
    return result


def estimate(episode, rates):
    """按本集外推一季。存在未定输入时保留已知部分，拒绝给出完整总价。"""
    prod = episode.get("production", {})
    count = number(prod.get("episodes", 1), "episodes", positive=True, integer=True)
    lane = prod.get("route", "A" if prod.get("remake") else "B")
    require(lane in ("A", "B") and not (lane == "B" and prod.get("remake")), "制作路线与转绘设置冲突")
    cfg = rates[lane]
    api = rates["api_usd"]
    fields(cfg, " ".join(load_plan(DEFAULT)[lane]), lane)
    fields(api, "video_in_sec video_out_sec returned_image", "api_usd")
    for key, value in {**cfg, **api}.items():
        number(value, key, integer=key == "images_season")
    fx = number(rates["cny_per_usd"], "cny_per_usd", positive=True)
    lengths = durations(episode["clips"])
    seconds = sum(lengths.values())
    require(prod.get("seconds", seconds) == seconds, f"分拍共 {seconds} 秒，与目标不符")
    segments = (prod.get("remake") or {}).get("segments", [])
    overrides = {**prod.get("input_seconds_by_clip", {}), **rates.get("input_seconds_by_clip", {})}
    refs, missing = input_lengths(episode["clips"], segments, overrides)
    warnings = ["按本集外推等长全季，默认参考量逐集相同。非视频项为调研中性假设，请按实际工时调整。",
                "API 标价估算，网页额度、现金实付另记。收入为假设，未核定资格时将 qualified_share 设为 0。"]
    if missing:
        warnings.append("缺输入视频总秒数，在 input_seconds_by_clip 补录：" + ", ".join(missing))
    base = seconds * count
    mult = 1 + cfg["retry"]
    season_input = number(rates.get("season_input_seconds", sum(refs.values()) * count),
                          "season_input_seconds")
    require(season_input >= sum(refs.values()), "整季视频输入秒数不能小于本集已知量")
    parts = {
        "video_out": base * mult * api["video_out_sec"],
        "video_in": season_input * mult * api["video_in_sec"],
        "images": cfg["images_season"] * api["returned_image"],
        "voice": cfg["voice_usd"] + base * cfg["tts_chars_sec"] / 1000 * cfg["tts_usd_1k"],
        "script": cfg["script_hours"] * cfg["script_hour_cny"] / fx,
        "post": (cfg["post_hours_season"] + count * cfg["post_hours_episode"]) * cfg["post_hour_cny"] / fx,
        "qa": cfg["qa_hours"] * cfg["qa_hour_cny"] / fx,
        **{k: cfg[k + "_cny"] / fx for k in ("music", "covers", "tools", "rights")},
    }
    cost = sum(parts.values())
    paid = number(rates.get("paid_labor_share", 0), "paid_labor_share")
    require(paid <= 1, "paid_labor_share 应 ≤1")
    labor = parts["script"] + parts["post"] + parts["qa"]
    cash = cost - labor * (1 - paid)
    video = parts["video_in"] + parts["video_out"]
    pilot = lane == "B" and count == 12 and seconds == 75
    caps = rates.get("limits") or (rates.get("pilot_limits", {}) if pilot else {})
    values = dict(video_usd=video, cash_cny=cash * fx, cash_usd=cash, season_usd=cost)
    limits = compare_limits(caps, values, missing)
    for key, comparison in limits.items():
        if comparison["status"] == "over":
            warnings.append(f"{key} 已超预算，请先调整参考量、重跑率或预算。")
    return dict(basis="API scenario only", lane=lane, episodes=count,
                source=rates["source"], checked=rates["checked"], assumptions=cfg,
                api_usd=api, cny_per_usd=fx, output_seconds=seconds,
                input_seconds=None if missing else sum(refs.values()), input_by_clip=refs,
                season_input_seconds=None if missing else season_input,
                labor_usd=round(labor, 2), paid_labor_share=paid, limits=limits,
                video_usd=None if missing else round(video, 2),
                cash_usd=None if missing else round(cash, 2),
                cash_cny=None if missing else round(cash * fx, 2),
                episode_cash_usd=None if missing else round(cash / count, 2),
                missing_inputs=missing, discard_share=round(1 - 1 / mult, 6),
                breakdown_usd={k: round(v, 5) for k, v in parts.items()},
                known_season_usd=round(cost, 2), season_usd=None if missing else round(cost, 2),
                episode_usd=None if missing else round(cost / count, 2),
                scenario=None if missing else forecast(cost, rates["scenario"]), warnings=warnings)


def validate_record(row):
    for key in ("id", "episode", "kind"):
        words(row[key], key)
    if row["kind"] == "ab":
        fields(row, "id episode kind experiment variant label views held3 completed shares follows", "ab")
        words(row["experiment"], "experiment")
        words(row["label"], "label")
        require(row["variant"] in ("A", "B"), "实验版本应为 A 或 B")
        views = number(row["views"], "views", integer=True, positive=True)
        for k in ("held3", "completed", "shares", "follows"):
            number(row[k], k, integer=True)
        require(row["completed"] <= row["held3"] <= views, "需满足完播数 ≤ 3 秒留存数 ≤ 播放数")
    elif row["kind"] == "actual":
        fields(row, "id episode kind channel category usd credits input_sec output_sec images note", "actual")
        words(row["category"], "category")
        require(row["channel"] in ("api", "web", "other"), "渠道应为 api/web/other")
        require("credits" not in row or row["channel"] == "web", "仅网页账可记额度")
        require("usd" in row or "credits" in row, "实耗需填已知金额或网页额度")
        for k in ("usd", "credits", "input_sec", "output_sec", "images"):
            if k in row:
                number(row[k], k, integer=k == "images")
    else:
        raise ValueError("记录类型应为 actual 或 ab")


def log(db, row):
    validate_record(row)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, time TEXT, data TEXT)")
        conn.execute("BEGIN IMMEDIATE")
        if row["kind"] == "ab":
            keys = ("kind", "episode", "experiment", "variant")
            for (data,) in conn.execute("SELECT data FROM events"):
                prior = json.loads(data)
                if all(prior.get(k) == row[k] for k in keys):
                    require(prior["label"] == row["label"], "同一实验版本的标签不一致")
        try:
            conn.execute("INSERT INTO events VALUES (?,?,?)",
                         (row["id"], datetime.now(timezone.utc).isoformat(),
                          json.dumps(row, ensure_ascii=False, allow_nan=False)))
        except sqlite3.IntegrityError as exc:
            raise ValueError("重复记录编号，已拒绝再次记账") from exc


def compare(variants):
    rates = {}
    for key, values in variants.items():
        rates[key] = {metric: round(values[metric] / values["views"], 6)
                      for metric in ("held3", "completed", "shares", "follows")}
    result = dict(counts=variants, rates=rates)
    if len(rates) == 2:
        a, b = variants["A"], variants["B"]
        pa, pb = a["held3"] / a["views"], b["held3"] / b["views"]
        result["held3_B_minus_A_pp"] = round((pb - pa) * 100, 3)
        if min(min(x["held3"], x["views"] - x["held3"]) for x in (a, b)) >= 10:
            margin = 1.96 * sqrt(pa * (1 - pa) / a["views"] + pb * (1 - pb) / b["views"])
            result["approx_95pct_pp_if_independent"] = [round(v * 100, 3) for v in (pb-pa-margin, pb-pa+margin)]
    return result


def summary(db):
    require(Path(db).is_file(), "未找到本地账本")
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        rows = [dict(json.loads(data), logged_at=t) for t, data in conn.execute("SELECT time,data FROM events ORDER BY rowid")]
    actual, tests = {}, {}
    for row in rows:
        ep = row["episode"]
        if row["kind"] == "actual":
            sums = actual.setdefault(ep, {}).setdefault(row["channel"], {})
            for k in ("usd", "credits", "input_sec", "output_sec", "images"):
                if k in row:
                    sums[k] = round(sums.get(k, 0) + row[k], 8)
        else:
            variants = tests.setdefault(ep, {}).setdefault(row["experiment"], {})
            target = variants.setdefault(row["variant"], {"label": row["label"]})
            require(target["label"] == row["label"], "同一实验版本的标签不一致")
            for k in ("views", "held3", "completed", "shares", "follows"):
                target[k] = target.get(k, 0) + row[k]
    return dict(actual=actual, known_usd=round(sum(r.get("usd", 0) for r in rows), 8),
                web_credits=sum(r.get("credits", 0) for r in rows),
                ab={ep: {k: compare(v) for k, v in exp.items()} for ep, exp in tests.items()},
                caution="只合计已录入的实耗。A/B 区间要求随机独立样本，平台自然流量仅作描述。", events=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="op", required=True)
    est = sub.add_parser("estimate")
    est.add_argument("episode")
    est.add_argument("--rates", default=DEFAULT)
    add = sub.add_parser("log")
    add.add_argument("db")
    add.add_argument("event")
    sub.add_parser("summary").add_argument("db")
    args = parser.parse_args()
    try:
        if args.op == "estimate":
            result = estimate(load_plan(args.episode), load_plan(args.rates))
        elif args.op == "log":
            row = load_plan(args.event)
            log(args.db, row)
            result = {"saved": row["id"]}
        else:
            result = summary(args.db)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
