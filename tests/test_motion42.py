"""V4.2 运动参照回归。只用自制几何视频，所有生成调用均替换为本地记录。"""
import json,shutil,sys,subprocess
from pathlib import Path
import numpy as np
import cv2
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from director42 import main,guide,compare,match
from measure40 import digest,metadata
from compare42 import paired
from kinematics42 import summarize,assign,angles,camera
from library42 import catalogue,store
from points42 import follow
from guide42 import export
from bind42 import bind,validate_reference
from fieldspec import load_plan
import takes42


def sample(n=24,phase=0,missing=0):
    rows=[]
    for i in range(n):
        center=[.2+.35*i/n+phase,.4]
        pts={"0":center,"11":[.4,.51],"12":[.6,.51]}
        tr=dict(id="body1",kind="body",points=pts,center=center,angles={"13":90},size=.3)
        rows.append(dict(frame=i,camera=None,change=1,tracks=[tr] if i>=missing else []))
    return summarize(dict(sha256="x",fps=24,version="4.2",start=0,end=n,width=180,height=320,
                          samples=rows,duration=n/24,models={}))


def video(p):
    rng=np.random.default_rng(51)
    x=rng.integers(0,255,(320,180,3),np.uint8)
    x=cv2.GaussianBlur(x,(5,5),0)
    writer=cv2.VideoWriter(str(p),cv2.VideoWriter_fourcc(*'mp4v'),24,(180,320))
    assert writer.isOpened()
    for i in range(30):writer.write(np.roll(x,i,axis=1))
    writer.release()
    return p


def spec(**args):
    return dict(source_track="body1",target_track="body1",**args)


def test_exact_and_shift():
    r=paired(sample(),sample(),spec())
    assert r["errors"]["angles"]["mae"]==r["errors"]["position"]["mae"]==0
    assert not r["approved"]
    v=paired(sample(),sample(phase=.15),spec())
    assert v["errors"]["position"]["mae"]==.15 and v["review"]


def test_masks_and_ambiguity():
    r=sample()
    for row in r["samples"][:12]:row["tracks"][0]["ambiguous"]=True
    m=paired(sample(),r,spec())
    assert not m["assessable"] and m["errors"]["position"]["mae"] is None
    assert not paired(sample(),sample(missing=20),spec())["assessable"]


def test_wrong_order_or_person():
    with pytest.raises(ValueError):paired(sample(),sample(),spec(anchors=[[15,17],[16,13]]))
    with pytest.raises(ValueError):paired(sample(),sample(),dict(source_track="body1",target_track="other"))
    with pytest.raises(ValueError):paired(sample(),sample(),spec(source_range=[-1,8]))


def test_events_keep_unwarped_error():
    r=paired(sample(),sample(),spec(anchors=[[9,16]],events=[dict(name="reach",source=9,target=16),dict(name="land",source=19)]))
    assert r["events"][0]["delta_ms"]==292 and r["events"][1]["delta_ms"] is None
    assert r["timeline"][9]["target"]==16


def test_observed_hold_and_order():
    e=dict(name="grip",source=1,source_end=19,target=11,target_end=17,basis="reviewed")
    match=paired(sample(),sample(),spec(events=[e,dict(name="flinch",source=8,target=10)]))
    assert match["events"][0]["duration_delta_ms"]==-500
    assert any("过短" in r for r in match["review"]) and any("反转" in r for r in match["review"])
    control=paired(sample(),sample(),spec(events=[dict(e,target=1,target_end=19)]))
    assert control["events"][0]["duration_delta_ms"]==0 and not any("保持" in r for r in control["review"])
    for key,value in [("target_end",28),("basis",""),("target",None),("source_end",1)]:
        with pytest.raises(ValueError):paired(sample(),sample(),spec(events=[dict(e,**{key:value})]))


def test_uncertain_guide(tmp_path):
    src=sample()
    for r in src["samples"][::2]:r["tracks"][0]["ambiguous"]=True
    with pytest.raises(ValueError,match="歧义"):export(src,dict(tracks=["body1"]),tmp_path/"out.mp4")


def test_geometry():
    assert angles("body",{"11":[0,0],"13":[1,0],"15":[1,1]},1)["13"]==90
    rng=np.random.default_rng(4)
    x=rng.integers(0,255,(180,320),np.uint8)
    assert abs(camera(x,np.roll(x,4,axis=1))["dx"]-4/320)<.002
    assert camera(x,x,np.zeros_like(x)) is None


def test_tracks_stop_after_occlusion():
    tr=sample()["samples"][0]["tracks"][0];history={};counters={}
    a=dict(tr);a.pop("id");b=dict(a)
    assign([a],history,0,counters);assign([b],history,5,counters)
    assert a["id"]!=b["id"]


def test_roi_and_resume(tmp_path):
    path=video(tmp_path/"source.mp4")
    out=tmp_path/"book"
    cfg=dict(source=path,shots=[dict(id="s1",first=0,end=30)])
    m=catalogue(cfg,out)
    assert not m[0]["approved"]
    j=out/"shot-s1.json";modified=j.stat().st_mtime_ns
    assert catalogue(cfg,out)==m and j.stat().st_mtime_ns==modified
    with pytest.raises(ValueError):catalogue(dict(cfg,limit=3),out)
    tracked=tmp_path/"tracked.json"
    follow(path,dict(analysis=j,id="pen",basis="test",seeds=[dict(frame=0,box=[.2,.2,.55,.5])]),tracked)
    t=load_plan(tracked);assert t['tracks']['pen']['coverage']>.9
    assert t['samples'][-1]['tracks'][0]['center'][0]>.45
    assert paired(t,t,dict(source_track="pen",target_track="pen"))["errors"]["position"]["mae"]==0


def test_short_and_no_raw(tmp_path):
    r=sample()
    with pytest.raises(ValueError):export(r,dict(mode="clip"),tmp_path/"raw.mp4")
    with pytest.raises(ValueError):export(sample(missing=15),dict(tracks=["body1"]),tmp_path/"no.mp4")
    with pytest.raises(ValueError):export(sample(n=150),dict(tracks=["body1"],seconds=4),tmp_path/"trunc.mp4")
    with pytest.raises(ValueError):export(r,dict(tracks=["body1","body1"]),tmp_path/"twice.mp4")


def test_generate_bind_and_verify(tmp_path):
    p=video(tmp_path/"src.mp4");t=sample()
    t["sha256"]=digest(p)
    a=tmp_path/"x.json";store(a,t)
    root=tmp_path/"guide"
    g=guide(dict(source=p,analysis=a,tracks=["body1"],seconds=8),root)
    v=root/"motion.mp4"
    assert g["active"]==[84,108] and not metadata(v)["audio"]
    ep=tmp_path/"episode.json";base=load_plan(ROOT/"assets/v35/episode.json")
    base["production"]={};store(ep,base)
    b=dict(video=v,manifest=root/"guide.json",id="A",subjects={"body1":"Eli"})
    out=tmp_path/"new.json"
    with pytest.raises(ValueError):bind(ep,[b],out)
    g.update(reviewed=True,basis="verified")
    store(b["manifest"],g)
    assert not bind(ep,[b],out)["submitted"]
    assert load_plan(out)["clips"][0]["mode"]=="motion"
    with pytest.raises(ValueError):validate_reference(v,dict(g,mode="clip"),base["clips"][0],"9:16")
    with pytest.raises(ValueError):validate_reference(v,dict(g,sha256="bad"),base["clips"][0],"9:16")


def test_raw_clip_local(tmp_path):
    p=video(tmp_path/"source.mp4");t=sample();t["sha256"]=digest(p)
    out=tmp_path/"g.mp4"
    m=export(t,dict(mode="clip",allow_source_pixels=True),out,p)
    assert not m["reviewed"] and m["active"]==[36,60] and metadata(out)["frames"]==96


def test_compare_real_files(tmp_path):
    f=video(tmp_path/"s.mp4");a=sample();a["sha256"]=digest(f)
    j=tmp_path/"x.json";store(j,a)
    cfg=spec(source=f,target=f,source_analysis=j,target_analysis=j,label="</script>")
    out=tmp_path/"compare"
    compare(dict(pairs=[cfg]),out)
    assert metadata(out/"pair-01.mp4")["frames"]==24
    assert '"</script>"' not in (out/"index.html").read_text('utf8')
    with pytest.raises(ValueError):match(cfg,f,j)


def test_accounts():
    rows=[dict(name=str(i),auth_ok=True,enabled=True,video_24h_count=i) for i in range(6)]
    rows[0]['busy']=True;rows[1]['auth_ok']=False;rows[2]['quota']=dict(weekly_used_pct=100);rows[3]['video_cooldown_left']=20
    assert takes42.eligible(dict(profiles=rows[::-1]))==['4','5']


def test_batch_lock_resume(tmp_path,monkeypatch):
    monkeypatch.setattr(takes42,'cli_path',lambda x:Path('muse_media.py'))
    monkeypatch.setattr(takes42,'preflight',lambda ep,key,c:(dict(mode="new",request=key,files=[]),key))
    called=[]
    def stub(cli,op,*args):
        if op=="doctor":return dict(profiles=[dict(name=n,enabled=True,auth_ok=True) for n in ['p','q']])
        called.append(args[args.index('--profile')+1])
        return dict(job_id=str(len(called)),log_file=str(tmp_path/'gone.log'))
    monkeypatch.setattr(takes42,'call',stub)
    ids=['a','b','c']
    assert not takes42.dispatch('x',ids,tmp_path)[0]['submitted'] and not called
    with pytest.raises(ValueError):takes42.dispatch('x',ids,tmp_path,True)
    r=takes42.dispatch('x',ids,tmp_path,True,True)
    assert r[-1]['state']=='deferred' and called==['p','q']
    assert takes42.dispatch('x',ids,tmp_path,True,True)[0]['state']=='unknown' and len(called)==2
    (tmp_path/'dispatch.lock').touch()
    with pytest.raises(FileExistsError):takes42.dispatch("x",ids,tmp_path,True,True)
