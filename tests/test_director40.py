"""独立构造的素材，不含回归剧集、角色或时码。"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from director40 import compile_episode, digest, load_plan, mapped, plan, report, review, save, source_shots
from measure40 import motion, scan, palette, track
from world40 import classify, ledger, segment
from sound40 import locate, RATE, audit
from repair40 import repair
from motion40 import interpolate


def video(path,kind):
    rng=np.random.default_rng(2024)
    x=rng.integers(0,255,(160,96,3),np.uint8)
    x=cv2.GaussianBlur(x,(7,7),0)
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),24,(96,160))
    assert writer.isOpened()
    for i in range(72):
        pos=i
        if kind=="repeat":
            pos=i//2
        if kind=="hold" and 18<=i<42:
            pos=17
        frame=np.roll(x,pos*2,axis=1)
        if kind=="color":
            frame[45:110,20:75]=(0,240,0) if i<36 else (0,0,240)
        if kind=="cut" and i>=36:
            frame=frame//5
        writer.write(frame)
    writer.release()
    return path


@pytest.mark.parametrize("kind,expected",[("repeat",True),("smooth",False),("hold",False),("cut",False)])
def test_cadence(tmp_path,kind,expected):
    m=scan(video(tmp_path/"a.mp4",kind))
    assert any(x["code"]=="运动夹帧" for x in m["issues"])==expected
    assert any(x["code"]=="静止候选" for x in m["issues"])==(kind=="hold")
    if kind=="cut":
        assert 36 in m["cuts"]


def beat(i,**kw):
    return dict(start=i,end=i+1,**kw)


def test_state():
    base={"A":{"zone":"in","constraint":"tied","injury":"cut","left":"rope"},
          "wall":{"open":False},"item":{"color":"red"}}
    rows,issues=ledger([beat(0,events=[{"once":"cross"}]),beat(1,enter={"A":{"zone":"out","constraint":"?","injury":""},
        "item":{"color":"blue","holder":"A","hand":"left"}},barrier="wall",events=[dict(once="cross",actor="A",free=True)])],base)
    assert rows[1]["after"]["A"]["constraint"]=="tied"
    assert {e["code"] for e in issues}>={"状态跳变","阻隔越界","持物来源","手部占用","受限动作","完成动作重复"}


def test_normal_door_and_reentry():
    rows,issues=ledger([beat(0,enter={"door":{"open":True},"A":{"zone":"foyer"}}),
       beat(1,barrier="door",exit={"A":{"zone":"hall"}},causes={"A.zone":"walk through"},events=[dict(once="entry")]),
       beat(2,jump=True,basis="a week later",events=[dict(once="entry")])])
    assert not issues and rows[1]["before"]["A"]["zone"]=="foyer"


def test_projected_force():
    _,issues=ledger([beat(0,events=[dict(contact=True,phases=["touch"],force=[1,0],response=[-1,0],requires=["secret"])])])
    assert len(issues)==3


def test_dialogue_30():
    assert [x["seconds"] for x in segment([beat(i) for i in range(60)])]==[30,30]
    assert classify('She whispers "I will punch you."')=="dialogue"


def test_fight():
    rows=[dict(start=i*4,end=i*4+4,shot="He kicks.") for i in range(7)]
    assert len(segment(rows))==7
    rows[0]["unit"]=rows[1]["unit"]="contact"
    chunks=segment(rows)
    assert chunks[0]["review"] and chunks[0]["beats"]==[0,1]
    with pytest.raises(ValueError):
        segment([beat(i,unit="all") for i in range(31)])


def test_mapping():
    with pytest.raises(ValueError):
        mapped([[0,0],[1,3],[3,2]],3,2)


@pytest.mark.parametrize("reflow",[True,False])
def test_compile(tmp_path,reflow):
    data=load_plan(ROOT/"assets/v40/watch.json")
    data["reflow"]=reflow
    episode=tmp_path/"base.json"
    shutil.copyfile(ROOT/"assets/v35/episode.json",episode)
    dst=tmp_path/"new.json"
    compile_episode(data,episode,dst)
    assert "caught breath" in dst.read_text("utf8")
    assert digest(episode)==data["episode_sha256"]
    data["beats"][0]["verified"]=False
    assert not plan(data)["ready"]
    with pytest.raises(ValueError):
        compile_episode(data,episode,tmp_path/"reject.json")


def test_correlation():
    x=np.zeros(RATE*2,np.float32)
    y=np.random.default_rng(82).normal(0,.15,2000).astype(np.float32)
    x[9000:11000]=y
    t,q=locate(x,y,.5)
    assert abs(t-9000/RATE)<1/RATE and q>.99
    assert locate(x,y*0,.5)==(None,0)


def test_audio_real_decode(tmp_path):
    path=video(tmp_path/"movie.mp4","smooth")
    fx=tmp_path/"pulse.wav"
    mix=tmp_path/"mix.mp4"
    subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anoisesrc=d=0.1:r=16000:seed=5",str(fx)],check=True)
    subprocess.run(["ffmpeg","-v","error","-i",str(path),"-i",str(fx),"-af","adelay=1000:all=1,apad=whole_dur=3",
                    "-c:v","copy","-c:a","aac",str(mix)],check=True)
    cue=dict(file=str(fx),trim=[0,.1],start=1,frame=24,track="impact")
    out,errors=audit(mix,scan(mix),dict(cues=[cue,dict(cue,frame=18)]))
    assert abs(out["timeline"][0]["delta_ms"])<10
    assert len([e for e in errors if e["code"]=="音效卡点"])==1
    assert any(e["code"]=="拟音重复候选" for e in errors)
    from foley40 import render
    demo=render(dict(film=str(mix),cues=[dict(cue,frame=30)]),tmp_path/"retimed")
    assert abs(demo["timeline"][0]["delta_ms"])<=1 and not demo["issues"]


def test_roi(tmp_path):
    p=video(tmp_path/"c.mp4","color")
    box=[.3,.4,.6,.52]
    samples=[dict(time=t,id="flag",box=box) for t in [.25,.75,2]]
    colors,alerts=palette(p,samples,24)
    assert len(alerts)==1 and alerts[0]["start"]==2
    trace,reason=track(p,dict(start=0,end=1,box=[.1,.01,.8,.25]),24,[12])
    assert len(trace)==12 and reason=="切镜"


def test_report_and_verdict(tmp_path):
    p=video(tmp_path/"a.mp4","smooth")
    out=tmp_path/"output";out.mkdir()
    cfg=dict(film=p,source=p,notes=[dict(source="视觉复核",code="核对",start=.5,end=1,
        note="</script>",fix="重看")],fixes=[dict(path=p,title="前后")])
    report(cfg,out)
    data=load_plan(out/"report.json")
    assert data["issues"][0]["images"]
    assert (out/data["fixes"][0]["path"]).is_file()
    assert '"</script>"' not in (out/"index.html").read_text("utf8")
    a=dict(revision=digest(out/"report.json"),votes={})
    assert not review(out,a)["approved"]
    for k in review(out,a)["pending"]:
        a["votes"][k]={"vote":"accept"}
    assert review(out,a)["approved"]
    a["votes"]["i0"]={"vote":"reject"}
    assert not review(out,a)["approved"]
    (out/data["film"]).write_bytes(b"changed")
    with pytest.raises(ValueError):
        review(out,a)


def test_source_mismatch(tmp_path):
    (tmp_path/"VIDEO.md").write_text("wrong","utf8")
    with pytest.raises(ValueError):
        source_shots(dict(fps=24,sha256="123abc"),tmp_path)


def test_repair(tmp_path):
    p=video(tmp_path/"a.mp4","smooth")
    other=video(tmp_path/"b.mp4","hold")
    out=tmp_path/"result";out.mkdir()
    cfg={"film":str(p),"replacement":str(other),"in":12,"out":48}
    with pytest.raises(ValueError):
        repair(dict(cfg,protected=[[8,14]]),out)
    r=repair(cfg,out)
    assert len(r["windows"])==3 and not r["approved"]
    assert any(i["code"]=="静止候选" for i in r["windows"][1]["after"]["issues"])


def test_mask(tmp_path):
    film=video(tmp_path/"a.mp4","smooth")
    other=video(tmp_path/"b.mp4","color")
    mask=tmp_path/"mask.mp4"
    w=cv2.VideoWriter(str(mask),cv2.VideoWriter_fourcc(*"mp4v"),24,(96,160))
    m=np.zeros((160,96,3),np.uint8)
    m[45:110,20:75]=255
    for i in range(72):
        w.write(m)
    w.release()
    out=tmp_path/"result";out.mkdir()
    repair({"film":film,"replacement":other,"mask":str(mask),"in":5,"out":45},out)
    from measure40 import frames
    before=next(frames(film,[20]))[1]
    after=next(frames(out/"after.mp4",[20]))[1]
    assert np.mean(cv2.absdiff(before[:30],after[:30]))<8
    assert after[62,39,1]>190 and after[62,39,2]<45


def test_world_geometric_hints():
    _,alerts=ledger([beat(0,events=[dict(reach=1,distance=2),dict(airborne=True,gravity=[0,-1],acceleration=[0,1])])])
    assert {a["code"] for a in alerts}=={"离手轨迹","超出可达范围"}
    assert not ledger([beat(0,events=[dict(reach=3,distance=2),dict(airborne=True,gravity=[0,-1],acceleration=[0,-2])])])[1]


def test_entry_boundaries():
    with pytest.raises(ValueError):
        segment([beat(0,hold=True),beat(1,new_scene=True)])
    for exit_state in ({"door":{"open":True},"A":{"zone":"outside"}},
                       {"A":{"zone":"outside"},"door":{"open":True}}):
        _,alerts=ledger([beat(0,barrier="door",exit=exit_state)],{"door":{"open":False},"A":{"zone":"inside"}})
        assert "阻隔越界" in [e["code"] for e in alerts]


def test_roundtrip_review(tmp_path):
    from director40 import prepare
    p=video(tmp_path/"clip.mp4","smooth")
    source=prepare(dict(source=p),tmp_path)
    source["shots"][0]["review"]["action"]="gate"
    save(tmp_path/"original.json",source)
    cfg=dict(source=p,film=p,source_review=tmp_path/"original.json",
             story=[dict(name="answer",start=0,end=2,actual=.1,not_before=1)])
    report(cfg,tmp_path)
    doc=load_plan(tmp_path/"report.json")
    assert doc["original"]["shots"][0]["review"]["action"]=="gate"
    assert "剧情缺失或次序" in [e["code"] for e in doc["issues"]]


def test_interpolate(tmp_path):
    path=video(tmp_path/"smooth.mp4","smooth")
    result=interpolate(path,0,22,40,tmp_path/"interp")
    assert result["repeat"]["near"]>result["motion"]["near"]
