import sys
from pathlib import Path
import numpy as np
import cv2
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from director40 import plan,report,review,load_plan,compile_episode,digest
from action41 import validate,STEPS,suggestions
from geometry41 import bar,checks

def rows():
    event=dict(contact=True,id="a",actor="R",target="B",part="finger",side="R",result="pain",visible_part="finger",visible_side="R",
               frames=dict(zip(STEPS,[0,4,8,11,15,19])),source="visual",basis="Side view",
               beats=dict(zip(STEPS,["approach","touch","index finger moves","recoil","loosen","hold hand"])))
    effect={"from":"a","target":"B","part":"finger","side":"R","result":"pain","frame":29}
    return [dict(start=0,end=1,events=[event]),dict(start=1,end=2,consequences=[effect])]

def alert(r):
    return [x["code"] for x in validate({},r,dict(fps=24,frames=48),[dict(start=1,end=2,text="He broke my finger!")])[0]]

def test_transfer_and_wrong_part():
    a=rows()
    assert not alert(a)
    a[1]["consequences"][0]["part"]="wrist"
    assert {"台词后果待核","动作与后果不符"}<=set(alert(a))

@pytest.mark.parametrize("field,value,code",[
    ("frames",{},"接触缺帧"),("visible_side","L","部位待核"),("visible_part","wrist","部位待核"),
    ("id",None,"接触信息不足"),("beats",{},"动作缺拍"),("basis","","待视觉复核")])
def test_evidence(field,value,code):
    r=rows();r[0]["events"][0][field]=value
    assert code in alert(r)

def test_order_and_force():
    a=rows();e=a[0]["events"][0]
    e["frames"]["reaction"]=e["frames"]["force"]
    e["beats"]["force"]="turn wrist"
    assert {"接触先后","接触部位冲突"}<=set(alert(a))

def test_old_phase_names_are_insufficient():
    e={"contact":True,"phases":["prepare","touch","force","release","settle"]}
    b=dict(shot="He grips a wrist.",verified=True,source="script",basis="test",start=0,end=5,events=[e])
    assert not plan(dict(beats=[b]))["ready"]
    assert "接触未拆解" in [x["code"] for x in plan(dict(beats=[dict(b,events=[])]))["issues"]]

def test_spatial_checks():
    r=rows();r[0].update(background={"bench":["a"]},barrier="rail",occlusion=dict(fixed=["head"],allowed=["arm"],crossed=["head"],reference="reviewed",verified_frames=[1,2,3]))
    r[1].update(background={"bench":[]},voice_mode="internal",speaking_mouth=True)
    assert {"局部越界","背景人员跳变","旁白口型待核"}<=set(alert(r))

def test_false_positives():
    assert suggestions("She smiles.", "I have a ring on my finger.")==[]
    assert not alert(rows())
    a=rows();a[0]["barrier"]="gate"
    assert "遮挡缺依据" in alert(a)
    a[0]["occlusion"]=dict(fixed=["head","torso"],allowed=["arm"],crossed=["arm"],reference="side angle",verified_frames=[2,3,4])
    assert not alert(a)

def test_rail():
    sample=np.full((160,112,3),190,np.uint8)
    sample[:,45:65]=[40,30,25]
    k=dict(anchor=[0,40],inspect=[45,140],half_width=10)
    assert bar(sample,55,k)["state"]=="ok"
    sample[60:118,43:67]=[30,40,160]
    assert bar(sample,55,k)["state"]=="gap"
    sample[:]=100
    assert bar(sample,55,k)["state"]=="lost"

def test_source_binding(tmp_path):
    p=tmp_path/"ref";p.write_bytes(b"one")
    a=rows();a[0]["reference_review"]=[dict(approved=True,file=str(p),sha256=digest(p),basis="reviewed")]
    assert not alert(a)
    p.write_bytes(b"two")
    assert "参考图已变" in alert(a)

def test_claim_requires_result():
    a=rows()
    a[0]["events"][0]["followup"]=True
    a[1]["consequences"]=[]
    assert {"结果未兑现","台词后果待核"}<=set(alert(a))


def test_missing_crossing_is_not_observation():
    a=rows()
    a[0]["occlusion"]=dict(fixed=["head"],allowed=["arm"],verified_frames=[3,5,8],reference="checked")
    assert "遮挡观察缺失" in alert(a)


def test_compile(tmp_path):
    base=tmp_path/"episode.json";base.write_bytes((ROOT/"assets/v35/episode.json").read_bytes())
    p=load_plan(ROOT/"assets/v41/plan.json")
    target=tmp_path/"made.json";compile_episode(p,base,target)
    assert "Touch the near rim" in load_plan(target)["clips"][0]["beats"][0]["acting"]
    p["beats"][0]["line"]="Replaced"
    with pytest.raises(ValueError):
        compile_episode(p,base,tmp_path/"changed.json")

def test_report_and_optional_model(tmp_path):
    p=tmp_path/"v.mp4"
    w=cv2.VideoWriter(str(p),cv2.VideoWriter_fourcc(*"mp4v"),24,(112,160))
    for i in range(48):
        x=np.full((160,112,3),190,np.uint8);x[:,45:65]=[40,30,25]
        if 4<i<15:x[60:118,43:67]=[30,40,160]
        w.write(x)
    w.release()
    cfg=dict(source=p,film=p,observations=rows(),rails=[dict(id="post",first=0,end=24,x=55,half_width=10,anchor=[0,40],inspect=[45,140])],
             hands=[dict(id="touch",first=0,end=3,expected=2,model=str(tmp_path/"missing.task"))])
    report(cfg,tmp_path)
    r=load_plan(tmp_path/"report.json")
    assert {"前景断裂候选","手部模型未运行"}<={x["code"] for x in r["issues"]}
    assert len(r["contacts"])==1 and (tmp_path/"frames/t11.jpg").exists()
    a=dict(votes={},revision=digest(tmp_path/"report.json"))
    a["votes"]={k:dict(vote="accept") for k in review(tmp_path,a)["pending"]}
    assert not review(tmp_path,a)["approved"]
    for v in a["votes"].values():v.update(comment="Inspected under occlusion")
    assert review(tmp_path,a)["approved"]
    (tmp_path/"frames/t29.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError):
        review(tmp_path,a)
