"""自制纹理、真实编解码和离线编译。"""
import sys,subprocess,shutil
from pathlib import Path
import cv2
import numpy as np
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from camera43 import propose,review as rehearse
from director40 import compile_episode,load_plan,plan,report,save,review
from measure40 import metadata,digest
from inspect43 import inspect,bind_checks
from story import compile_plan,read_episode
from kinematics42 import camera
from action41 import anatomy

def test_ambiguous_foreground():
    rng=np.random.default_rng(51)
    frame=np.zeros((300,300),np.uint8)
    frame[95:205,95:205]=rng.integers(0,255,(110,110),np.uint8)
    assert camera(frame,np.roll(frame,3,axis=1)) is not None
    assert camera(frame,np.roll(frame,3,axis=1),require_border=True) is None
    assert "shoulder" in anatomy("按住左肩衣料")

def lens(move="fixed",**changes):
    c=propose(dict(subject="Ada",shot="Ada waits."))
    c.update(move=move,speed="still" if move=="fixed" else "steady",checked=True,basis="Reviewed pose")
    c.update(changes)
    return c

def example():
    return load_plan(ROOT/"assets/v43/plan.json")

def test_draft_cli(tmp_path):
    p=tmp_path/"draft.json"
    subprocess.run([sys.executable,"scripts/director40.py","draft","assets/v35/episode.json","--out",str(p)],cwd=ROOT,check=True)
    j=load_plan(p)
    assert j["version"]=="4.3" and j["beats"][2]["lens"]["link"]=="reverse"
    assert plan(j)["pending"]==[0,1,2,3]

def test_compile_still_and_motion(tmp_path):
    src=tmp_path/"ep.json"
    shutil.copyfile(ROOT/"assets/v35/episode.json",src)
    j=example()
    assert plan(j)["ready"]
    out=tmp_path/"staged.json"
    compile_episode(j,src,out)
    clips=compile_plan(read_episode(out),tmp_path)
    assert "dolly in" in clips[1]["request"] and "shift focus" in clips[1]["request"]
    assert "dolly in" not in load_plan(out)["clips"][1]["beats"][0]["opening_camera"]
    assert "His smile vanishes" in clips[1]["request"]
    assert digest(src)==j["episode_sha256"]

def test_reference_protection(tmp_path):
    src=tmp_path/"episode.json";shutil.copyfile(ROOT/"assets/v35/episode.json",src)
    j=example()
    j["beats"][0]["lens"]["anchors"]=["Unattached"]
    j["beats"][0]["lens"]["references"]={}
    with pytest.raises(ValueError,match="参考图"):
        compile_episode(j,src,tmp_path/"out.json")
    assert not (tmp_path/"out.json").exists()

def test_casebook_is_advisory(tmp_path):
    j=example()
    cards=plan(j)["camera"]
    hits=[r for c in cards for r in c["examples"]]
    assert hits and all("evidence" in r and "prompt" not in r for r in hits)
    assert "half a meter" in cards[2]["direction"]
    src=tmp_path/"episode.json";shutil.copyfile(ROOT/"assets/v35/episode.json",src)
    j["beats"][0]["lens"]["references"]={"profile":"Watch"}
    with pytest.raises(ValueError,match="用途"):compile_episode(j,src,tmp_path/"out.json")

@pytest.mark.parametrize("update",[
    dict(move=["fixed","push"]),dict(speed="fast"),dict(peak=dict(at=4,cue="blink")),
    dict(rack=dict(at=2,duration=3,to="viewer")),dict(forbid=["fixed"]),
    dict(subject="@Image2"),dict(close="场景"),dict(height="aerial"),dict(unknown=True)])
def test_bad_card(update):
    j=example()
    j["beats"][0]["lens"].update(update)
    with pytest.raises(ValueError):plan(j)

def test_link_guard():
    j=example();j["beats"][1]["lens"]["axis"]="B"
    assert any("越轴" in x["note"] for x in plan(j)["issues"])
    j=example();j["beats"][1]["lens"].update(link="continue",travel="left")
    assert any("续拍" in x["note"] for x in plan(j)["issues"])
    j=example();j["beats"][0]["lens"].update(move="arc_left",speed="slow")
    assert not plan(j)["ready"]
    j=example();j["beats"][0]["lens"]["checked"]=False
    assert not plan(j)["ready"]
    j=example();j["beats"][0]["hold"]=True
    assert not plan(j)["ready"]

def test_aggregate_and_old():
    old=load_plan(ROOT/"assets/v41/plan.json")
    assert not plan(old)["camera"] and plan(old)["ready"]
    beats=[dict(shot="Ada waits.",start=i*10,end=i*10+10,kind="dialogue",source="script",
                basis="approved",verified=True,lens=lens(link="scene" if not i else "continue")) for i in range(3)]
    d=plan(dict(version="4.3",beats=beats))
    assert d["ready"] and len(d["segments"])==1 and d["segments"][0]["seconds"]==30
    beats[0]["original_camera"]="Pan right."
    assert rehearse(dict(beats=beats))[1]
    assert propose(dict(shot="Ada runs."))["move"]=="follow"
    assert propose(dict(shot="Ada waits.",acting=dict(peak="sigh")))["move"]=="push"

def film(path,style):
    rng=np.random.default_rng(13)
    raw=cv2.GaussianBlur(rng.integers(0,255,(240,320,3),np.uint8),(3,3),0)
    out=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),24,(320,240))
    assert out.isOpened()
    for i in range(36):
        x=raw.copy()
        if style=="rack":
            a=0 if i>=16 else 160
            x[:,a:a+160]=cv2.GaussianBlur(x[:,a:a+160],(21,21),6)
        if style=="zoom":
            x=cv2.warpAffine(x,cv2.getRotationMatrix2D((160,120),0,1+i*.004),(320,240))
        if style=="pan":x=np.roll(x,-i,axis=1)
        if style=="return":x=np.roll(x,2*min(i,35-i),axis=1)
        if style=="blank":x[:]=0
        out.write(x)
    out.release()
    return metadata(path)

def spec(meta,move="fixed",**kw):
    return dict(id="sample",first=0,end=36,film_sha256=meta["sha256"],lens=lens(move),**kw)

@pytest.mark.parametrize("style,move,warn",[
    ("pan","pan_right",None),("pan","pan_left","相反"),("pan","fixed","漂移"),
    ("return","fixed","漂移"),("return","pan_left","方向不稳定"),("still","fixed",None),("zoom","push",None),
    ("zoom","pull","相反"),("blank","fixed","不足"),("still","arc_left","视差")])
def test_actual_video(tmp_path,style,move,warn):
    path=tmp_path/"test.mp4";m=film(path,style)
    checks,items=inspect(path,m,[spec(m,move)])
    assert not checks[0]["approved"]
    assert (warn in items[0]["note"]) if warn else not items

def test_rack_and_peak(tmp_path):
    f=tmp_path/"focus.mp4";m=film(f,"rack")
    s=spec(m,focus_regions=[[.06,.2,.46,.76],[.56,.2,.96,.76]],observed_peak=22,basis="checked")
    s["lens"].update(rack=dict(at=.5,duration=.3,to="the clock"),peak=dict(at=.4,cue="lift gaze"))
    r,flags=inspect(f,m,[s])
    assert 15<=r[0]["focus"]["frame"]<=17 and r[0]["peak_delta_ms"]==517
    assert any("峰值偏移" in x["note"] for x in flags)
    m.update(cuts=[0,15])
    assert inspect(f,m,[s])[0][0]["overview"] is None
    s["film_sha256"]="stale"
    with pytest.raises(ValueError,match="版本"):inspect(f,m,[s])

def test_check_binding_report_and_review(tmp_path):
    v=tmp_path/"clip.mp4";m=film(v,"pan")
    cfg=tmp_path/"project.json";save(cfg,dict(source=str(v),film=str(v)))
    binding=dict(project=cfg,plan=ROOT/"assets/v43/plan.json",
                 ranges=[dict(id="close",bind=["A",1],first=0,end=36)])
    project=bind_checks(binding)
    dst=tmp_path/"review";dst.mkdir()
    report(project,dst)
    data=load_plan(dst/"report.json")
    assert data["camera_checks"][0]["overview"]["dx"]<-.06
    assert "摄影复核" in [x["code"] for x in data["issues"]]
    answers=dict(revision=digest(dst/"report.json"),votes={})
    assert review(dst,answers)["requires_reason"]
    (dst/"frames/t0.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError):review(dst,answers)
