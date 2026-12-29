"""新编译路径对实际模型请求的约束，测试不触发媒体服务。"""
import copy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import director
import story
from fieldspec import load_plan


def scene():
    return load_plan(ROOT / "assets/v44/episode.json")


def compile_one(plan, folder, idx=0):
    return story.compile_plan(copy.deepcopy(plan), folder)[idx]


def test_workflow(tmp_path):
    p = ROOT / "assets/v44/episode.json"
    result = director.main(["plan", str(p), "--out", str(tmp_path / "ready")])
    assert not result["submitted"]
    m = load_plan(tmp_path / "ready/manifest.json")
    assert "direction40" not in m and "rehearsal" not in m
    radio, latch = m["videos"]
    assert radio["ratio"] == "9:16" and radio["locale"] == "en-US"
    assert "0-5s" not in radio["request"] and "0-1.5s" in latch["request"]
    assert 'Ben off camera' in radio["request"]
    for b in radio["clip"]["beats"]:
        assert radio["request"].count(b["line"]) == 1
    image = m["images"]["Still_OnAir_01"]
    assert [x["name"] for x in image["files"]] == ["June", "Studio"]
    assert "Ben" not in image["request"] and "Ease closer" not in image["request"]
    assert "photograph" not in m["images"]["Still_Latch_01"]["request"]
    assert "photograph" in latch["request"]
    assert radio["request"] == (tmp_path / "ready/OnAir.muse.txt").read_text("utf8")


def test_cut_reset(tmp_path):
    p = scene()
    first, other = p["clips"][1]["beats"]
    other["camera"] = "Dolly in toward her hand."
    with pytest.raises(ValueError, match="机位冲突"):
        compile_one(p, tmp_path)
    other["cut"] = True
    c = compile_one(p, tmp_path, 1)
    assert len(c["files"]) == 1 and "Cut." in c["request"]
    other["still"] = "Fingers below brass."
    assert len(compile_one(p, tmp_path, 1)["files"]) == 2


@pytest.mark.parametrize("key", ["trigger","response"])
def test_event_missing(tmp_path, key):
    p = scene()
    del p["clips"][1]["beats"][1]["interaction"][key]
    with pytest.raises(ValueError, match=key):
        compile_one(p,tmp_path)


def test_only_still(tmp_path):
    p = scene()
    del p["clips"][1]["beats"][0]["still"]
    with pytest.raises(ValueError, match="still"):
        compile_one(p, tmp_path)


def test_no_accidental_muting(tmp_path):
    p = scene()
    p["clips"][0]["sound"] = "No dialogue."
    with pytest.raises(ValueError, match="静音"):
        compile_one(p, tmp_path)


def test_clip_bound(tmp_path):
    p = scene()
    b = p["clips"][0]["beats"][-1]
    b["end"] = 30
    assert compile_one(p,tmp_path)["duration"] == 30
    b["end"] = 31
    with pytest.raises(ValueError):
        compile_one(p,tmp_path)


@pytest.mark.parametrize("goal,shot",[
    ("夜店打斗","One man swings. The other ducks and catches his wrist."),
    ("抓手指","A hand traps one finger. The sleeve pulls away."),
    ("追逐","Two couriers chase each other along the street.")])
def test_no_bad_case(tmp_path,goal,shot):
    p = scene()
    c = p["clips"][0]
    c["goal"] = goal
    c["beats"] = [dict(shot=shot, end=5, still="Wide two-shot in a real hallway.")]
    compiled = compile_one(p,tmp_path)
    assert not compiled["design"]["casebook"]["selected"]
    assert "magic" not in compiled["request"]


def test_case_advisory(tmp_path):
    p = scene()
    c = p["clips"][0]
    c["casebook"]="auto"
    c["beats"][-1]["camera"]="Reverse shot."
    c["beats"][-1]["cut"]=True
    a = compile_one(p,tmp_path)
    assert a["design"]["casebook"]["selected"]
    assert "score" not in a["design"]["casebook"]["selected"]
    c["casebook"]="off"
    assert a["request"] == compile_one(p,tmp_path)["request"]


def test_infer_contact_and_keep_order(tmp_path):
    p = scene()
    c = p["clips"][1]
    c["beats"] = [dict(end=4,still="Two bare hands apart.",shot="A hand reaches forward.",
                       interaction=dict(trigger="A thumb lands on the rim.",
                                        response="The brass bends.",exit="The grip opens."))]
    m = compile_one(p,tmp_path,1)
    assert "contact" in m["request"]
    assert m["request"].index("thumb") < m["request"].index("bends") < m["request"].index("grip")
    assert "second" not in m["prompt"]


@pytest.mark.parametrize("issue,key", [("grip","shot"),("slow","acting"),("overlap","camera"),
    ("space","shot"),("drift","camera"),("ignored","shot"),("prop","shot"),("sound","fx")])
def test_feedback(tmp_path,issue,key):
    p = scene()
    prev = compile_one(p,tmp_path,1)
    (tmp_path/"previous.json").write_text(json.dumps(dict(videos=[prev])),"utf8")
    clip = p["clips"][1]
    clip["revision"]=dict(manifest="previous.json",issue=issue,evidence="1.2 秒，需复看")
    clip["beats"][0]["shot"] += "  "
    with pytest.raises(ValueError,match="未针对"):
        compile_one(p,tmp_path)
    clip["beats"][0][key] = "A single click." if key=="fx" else "Side view of the brass rim."
    m = compile_one(p,tmp_path,1)
    assert "需复看" in m["warnings"][-1] and "previous.json" not in m["request"]
    assert prev["request"] != m["request"]


def test_copy_audio_conflict(tmp_path):
    p = scene()
    p["assets"]["Track"] = dict(role="audio",path="track.wav")
    p["clips"][1]["copy_audio"]="Track"
    with pytest.raises(ValueError,match="复制原声"):
        compile_one(p,tmp_path)


def test_a_gesture_is_not_a_grip(tmp_path):
    p = scene()
    p["clips"][0]["beats"][0]["shot"] = "A breath catches. June points a finger at the clock."
    assert "局部抵抗" not in compile_one(p,tmp_path)["design"]["casebook"]["status"]


def test_prop_on_floor_is_not_another_disarm(tmp_path):
    p = scene()
    b = p["clips"][1]["beats"][1]
    b["shot"] = "He drops to the carpet. The baton stays behind him."
    assert "重心" in compile_one(p,tmp_path,1)["design"]["casebook"]["status"]


def test_wardrobe_source_is_not_costume(tmp_path):
    p = scene()
    p["assets"]["Coat"] = {"role":"character", "outfit_for":"June", "from":["June"],
        "path":"coat.png", "draw":"A raincoat over a cream shirt."}
    story.compile_plan(p,tmp_path)
    req = story.drawing(p,"Coat",tmp_path)["request"]
    assert "navy sweater" not in req and "raincoat" in req and "silver cuff" in req
