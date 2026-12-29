"""离线提示词回归，不提交生成任务。"""
import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from fight43 import audit,build,compose,load_plan
from director40 import plan,save
from camera43 import examples, fight_examples

demo=ROOT/'assets/v43/fight.json'
def test_operational(tmp_path):
    p=tmp_path/'generated'
    r=build(demo,p)
    assert r['ready'] and not r['submitted'] and r['missing']
    film=(p/'prompts/Mitt.muse.txt').read_text('utf8')
    image=(p/'prompts/image.001.muse.txt').read_text('utf8')
    direct=(p/'direct/Mitt.muse.txt').read_text('utf8')
    assert '1.22-1.34s' in film and 'At 1.22s' in film
    assert 'mitt compresses' not in image and 'Start this shot at' in film
    assert 'Start this shot at' not in direct and 'Opening:' in direct
    assert '独立排练' not in film and not audit(film)
    with pytest.raises(FileExistsError):build(demo,p)

def test_review_gate(tmp_path):
    cfg=load_plan(demo)
    cfg['takes'][0]['checked']=False
    save(tmp_path/'in.json',cfg)
    r=build(tmp_path/'in.json',tmp_path/'draft')
    assert r['pending']==[0] and not r['ready']
    assert not (tmp_path/'draft/prompts').exists()

@pytest.mark.parametrize("k,v",[
    ("left","Sam"),("camera","arc_left"),("cue","smash"),
    ("timing",[0,1,1.01,1.12,2,3]),("timing",[0,.5,1,2,2.1,3]),
    ("timing",[0,1,1.3,1.4,2,4]),("part","wrist"),("seconds",8),
    ("shot","Fixed camera then orbit."),("shot","Shatter the glass then shove the fighter."),
    ("still","Sam is waiting."),("support","@Image1"),("target","Gym"),("checked","false")])
def test_reject(k,v):
    x=load_plan(demo);x['takes'][0][k]=v
    with pytest.raises(ValueError):compose(x)

def test_link():
    x=load_plan(demo)
    a=x['takes'][0]
    b=dict(a,id='Next',state_in=a['state_out'],**{'from':'Mitt'})
    x['takes'].append(b)
    assert plan(compose(x)[1])['ready']
    b.update(state_in='The pad vanishes')
    with pytest.raises(ValueError,match='继承'):compose(x)
    b.update(state_in=a['state_out'],left='Sam',right='Ava')
    with pytest.raises(ValueError,match='站位'):compose(x)

def test_audit():
    def flags(s):return {m['code'] for m in audit(s)}
    assert not flags("A quiet conversation. No fighting or camera rolls.")
    assert '机位冲突' in flags("Fixed angle. A Dutch tilt with the impact.")
    assert '机位冲突' not in flags("Locked-off wide view. Avoid: orbit.")
    assert '多次独立交互' in flags("Glass shatters as another man shoves the performer.")
    assert '无阶段时码' in flags("A kick misses the pad.")
    assert '无阶段时码' not in flags("0-2s A kick misses the pad.")
    assert '缺对方反应' in flags("A punch in midair.")
    assert not flags('He whispers "Start the fight" and walks away.')
    rows=examples('fight','fixed','9:16')
    assert rows and all("combat" in r['matched'] for r in rows)

def test_fight_style_and_opening():
    x=load_plan(demo)
    rows=plan(compose(x)[1])["camera"][0]["examples"]
    assert rows and all(s["evidence"]=="writing-guide" for s in rows)
    assert "fight-weight" in [s["id"] for s in rows]
    assert fight_examples(dict(shot="A stage bottle breaks."),"fixed","9:16")[0]["id"]=="fight-breakaway"
    t=x["takes"][0]
    t["state_out"]=t["still"]
    with pytest.raises(ValueError,match="首帧"):compose(x)
