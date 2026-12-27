import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
if (ROOT/"skills/muse-drama-director").exists():
    ROOT=ROOT/"skills/muse-drama-director"
sys.path.insert(0,str(ROOT/"scripts"))
import story, director, cut34, take34, voice35
from fieldspec import load_plan


class Film35(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        self.p=load_plan(ROOT/"assets/v35/episode.json")
        self.file=self.d/"episode.json"
        self.a=self.p["assets"]
        self.b=self.p["clips"][1]

    def compile(self):
        return story.compile_plan(self.p,self.d)

    def save(self):
        self.file.write_text(json.dumps(self.p),encoding="utf8")

    def test_lock(self):
        c=self.compile()
        for req in [story.drawing(self.p,k,self.d)["request"] for k in ("Watch","Still_A_01")]+[x["request"] for x in c]:
            self.assertIn("Hexagonal case",req)
        self.assertIn("Her eyes stay",c[0]["request"])
        self.assertNotIn("走针",c[1]["request"])

    def test_export(self):
        self.save()
        director.main(["plan",str(self.file),"--out",str(self.d/"out")])
        rows=load_plan(self.d/"out/rehearsal.json")["beats"]
        self.assertEqual(rows[0]["status"],"无声样")
        self.assertTrue(rows[-1]["protect"])
        self.assertIn("反打",rows[-1]["join"])

    def test_voice(self):
        self.a["Sample"]=dict(role="voice",path="media/sample.wav")
        self.a["Nora"]["speech"]["voice"]="Sample"
        request=self.compile()[0]["request"]
        self.assertIn("@Audio1",request)
        self.assertNotIn("low and measured",request)

    def test_voice_conflict(self):
        for i,k in enumerate(("One","Two")):
            self.a[k]=dict(role="voice",path=k+".wav")
            self.p["clips"][i]["beats"][0]["voice"]=k
        with self.assertRaisesRegex(ValueError,"声样冲突"):
            self.compile()

    def test_no_leak(self):
        self.a["Watch"]["anchors"]="表壳"
        with self.assertRaises(ValueError):
            self.compile()

    def test_action(self):
        self.b["join"]="action"
        self.save()
        self.assertNotIn("frame",self.compile()[1]["clip"]["beats"][0])
        with patch.object(director,"invoke") as run,self.assertRaisesRegex(ValueError,"审核尾帧"):
            director.main(["video",str(self.file),"B","--submit","--out",str(self.d/"b.mp4")])
        run.assert_not_called()

    def test_protected(self):
        cuts=[{"file":"b","in":20,"out":70,"timeline_in":0}]
        events=[{"file":"b","in":i,"out":i+5,"reason":"tick"} for i in (30,50)]
        cut34.check_events(cuts,events)
        for bad in [[],cuts*2,[{**cuts[0],"out":51}]]:
            with self.assertRaises(ValueError):
                cut34.check_events(bad,events)
        with self.assertRaises(ValueError):
            cut34.check_events(cuts,events[::-1])

    def test_signal(self):
        source=self.d/"test.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=blue:s=180x320:d=8:r=24",
                        "-f","lavfi","-i","sine=frequency=500:duration=11","-c:v","libx264",str(source)],check=True)
        out=self.d/"voice.wav"
        voice35.extract(source,out,0,10)
        self.assertGreater(out.stat().st_size,470000)
        with self.assertRaises(ValueError):
            voice35.extract(source,out,0,10)
        self.save()
        video=self.d/"short.mp4"
        subprocess.run(["ffmpeg","-v","error","-i",str(source),"-t","8","-c","copy",str(video)],check=True)
        take34.audit(self.file,"A",video,self.d/"qc")
        page=(self.d/"qc/复核.html").read_text(encoding="utf8")
        self.assertIn("Hexagonal case",page)
