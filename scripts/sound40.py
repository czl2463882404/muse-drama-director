"""独立事件轨。成片瞬态只是候选，已知干声可用归一化相关定位。"""
import json
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np

from measure40 import command, issue

RATE = 16000
TRACKS = "dialogue vo breath room footstep cloth metal glass door impact drop siren accent music pause other".split()


def pcm(path):
    return np.frombuffer(command("ffmpeg","-v","error","-i",path,"-map","0:a:0","-ac","1","-ar",RATE,
                                 "-f","f32le","-"),np.float32)


def loud(path):
    r = subprocess.run(["ffmpeg","-hide_banner","-nostats","-i",str(path),"-map","0:a:0","-af",
                        "loudnorm=print_format=json","-f","null","-"],stderr=subprocess.PIPE,check=True)
    out = r.stderr.decode("utf8","replace")
    data = json.loads(out[out.rfind("{"):out.rfind("}")+1])
    return {k:data[k] for k in ("input_i","input_tp","input_lra")}


def read_srt(path):
    if not path:
        return []
    def seconds(t):
        h,m,s = t.replace(",",".").split(":")
        return 3600*int(h)+60*int(m)+float(s)
    result = []
    for block in re.split(r"\n\s*\n",Path(path).read_text("utf-8-sig").strip()):
        lines = block.splitlines()
        if len(lines)<3 or "-->" not in lines[1]:
            raise ValueError("SRT 时间码格式错误 "+block[:60])
        a,b = [seconds(t.strip()) for t in lines[1].split("-->")]
        result.append(dict(start=a,end=b,text=" ".join(lines[2:])))
    return result


def transient(x):
    size = RATE//100
    if len(x)<size*3:
        return [],[]
    frames = x[:len(x)//size*size].reshape(-1,size)
    env = np.sqrt(np.mean(frames**2,axis=1))
    db = 20*np.log10(env+1e-7)
    spec = np.abs(np.fft.rfft(frames*np.hanning(size)))
    flux = np.maximum(np.diff(spec,axis=0),0).sum(axis=1)
    threshold = max(.1,np.percentile(flux,92))
    hits = [round((i+1)/100,2) for i,y in enumerate(flux)
            if y>threshold and y==max(flux[max(i-6,0):i+7]) and db[i+1]>-48]
    return hits,db.round(1).tolist()


def locate(mix,clip,expected,radius=.75):
    a = max(0,round((expected-radius)*RATE))
    b = round((expected+radius)*RATE)+len(clip)
    region = mix[a:b]
    if len(region)<len(clip) or len(clip)<RATE*.02 or np.max(np.abs(clip))<1e-5:
        return None,0
    corr = cv2.matchTemplate(region.reshape(1,-1),clip.reshape(1,-1),cv2.TM_CCORR_NORMED)[0]
    k = int(np.argmax(corr))
    return (a+k)/RATE,round(float(corr[k]),4)


def audit(path, meta, cfg):
    fps,dur = meta["fps"],meta["duration"]
    subs = read_srt(cfg.get("srt"))
    issues, timeline = [],[]
    previous = 0
    for j,s in enumerate(subs,1):
        a,b = s["start"],s["end"]
        timeline.append(dict(**s,track="vo" if j in cfg.get("vo",[]) else "dialogue",origin="字幕时间，声源待听辨"))
        if a<previous or b<=a or b>dur+.02 or a<0:
            issues.append(issue("字幕时间",max(0,min(a,dur-1/fps)),min(dur,max(b,a+1/fps)),
                     f"第 {j} 条重叠 {max(0,previous-a):.3f}s 或越界","逐帧调出点，同步核对烧录字幕","中","高"))
        previous = b
    if not meta["audio"]:
        return dict(timeline=timeline,subtitles=subs),issues+[issue("缺声轨",0,dur,"成片无音频","检查导出映射")]
    offset = meta["audio_offset"]
    audio = pcm(path)
    hits,db = transient(audio)
    hits = [round(t+offset,4) for t in hits]
    level = loud(path)
    if float(level["input_tp"])>-.5 or not -25<=float(level["input_i"])<=-11:
        issues.append(issue("混音复核",0,dur,str(level),"按交付平台复听并测真峰值，检查限幅"))
    if abs(offset)>.08 or (meta["audio_duration"] and abs(meta["audio_duration"]+offset-dur)>.12):
        issues.append(issue("音轨边界",0,dur,"音视频起点或终点差异较大","核对首尾和长段漂移"))
    stem = pcm(cfg["fx_stem"]) if cfg.get("fx_stem") else None
    library = {}
    last = {}
    for raw in cfg.get("cues",[]):
        e = dict(raw)
        track = e["track"]
        if track not in TRACKS:
            raise ValueError("未知声音轨 "+track)
        t = e["start"]
        if not 0<=t<dur:
            raise ValueError("声音事件超出成片范围")
        key = (track,e.get("name"))
        if key in last and abs(t-last[key])<.09:
            issues.append(issue("拟音重复候选",t,min(t+.15,dur),str(key),"检查重复铺轨与有意回响"))
        last[key] = t
        if track=="pause":
            values = db[max(0,round((t-offset)*100)):round((e["end"]-offset)*100)]
            if values and np.median(values)>e.get("max_db",-32):
                issues.append(issue("静默被填充",t,e["end"],"停顿内底声偏高","分轨听辨，保留底噪与换气"))
        if "file" in e:
            f = e.pop("file")
            if f not in library:
                library[f] = pcm(f)
            a,b = [round(v*RATE) for v in e["trim"]]
            clip = library[f][a:b]
            if len(clip)!=b-a or not len(clip):
                raise ValueError("干声截取范围错误")
            onset = np.flatnonzero(np.abs(clip)>.18*np.abs(clip).max())
            e["attack"] = round(onset[0]/RATE,4) if len(onset) else None
            # 先独立定位分轨，再让成片混音证实同一延迟，避免相似撞击峰吸附。
            limit=min(len(clip),round((dur-t)*RATE))
            part=clip[:limit]
            found,quality=locate(stem,part,t) if stem is not None else (None,0)
            e["stem_correlation"]=quality
            reliable=quality>=.75 and e["attack"] is not None and e["attack"]<len(part)/RATE
            if reliable:
                e["stem_attack"]=round(found+e["attack"],4)
            at,score=locate(audio,part,(found if reliable else t)-offset,.10 if reliable else .75)
            e["correlation"] = score
            corroborated=reliable and score>=.07 and abs(at+offset-found)<.002
            if (corroborated or (not reliable and score>=.16)) and e["attack"] is not None and e["attack"]<limit/RATE:
                e["detected"] = round(at+offset+e["attack"],4)
                e["match_basis"]="独立分轨与混音延迟相符" if corroborated else "仅混音，待核"
        if "frame" in e:
            action = e["frame"]/fps
            if not 0<=e["frame"]<meta["frames"]:
                raise ValueError("动作帧越界")
            nearby = [h for h in hits if abs(h-action)<.4]
            e["nearest_transient"] = min(nearby,key=lambda h:abs(h-action),default=None)
            actual = e.get("detected")
            if actual is not None:
                e["delta_ms"] = round(1000*(actual-action))
                e["suggest_start"] = round(max(0,action-e["attack"]),4)
            if actual is None or abs(actual-action)>e.get("tolerance",2/fps):
                reason = "未可靠匹配干声" if actual is None else f'干声起音相对动作 {e["delta_ms"]:+d} ms'
                issues.append(issue("音效卡点",min(t,action),min(dur,max(t,action)+.18),
                    e.get("name",track)+" "+reason,"检查画面接触帧和原生声，防止二次叠击",confidence="中" if actual else "低",
                    source="波形与动作标注", evidence=[action]))
        timeline.append(e)
    return dict(level=level,transients=hits,rms_db_10ms=db,subtitles=subs,
                timeline=sorted(timeline,key=lambda e:e["start"])),issues
