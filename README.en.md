# Muse Drama Director

[中文](README.md) · [Production guide](references/production35.md) · [License](LICENSE)

An independent agent skill for English-language vertical dramas. Adapt a licensed episode or start with an original script. Track character references, wardrobe changes, props, dialogue timing and continuity across shots. The default workflow uses cinematic stills without 3D modeling.

## V4.4 prompt direction

Run `python -X utf8 scripts/director.py plan assets/v44/episode.json --out out/night` with Python 3.11. Read the actual image and video requests in the output folder. New projects use `"compiler":"4.4"` under production. A still describes the opening, an interaction can specify cause and response, and shots with cuts or synchronized action use time ranges. Existing projects keep their previous compiler. See the [director guide](references/directing44.md) and [installation notes](references/research44.md). Offline tests do not establish generated video quality.

## V4.3 camera direction

Plan a primary move, framing, screen direction, focus and performance beats. Bind the shot plan to actual frame ranges and inspect background motion and focus changes in a local report. Measurements require visual review. See the [camera guide](references/camera43.md) and [action references](references/motion42.md).

Install FFmpeg and ffprobe, then run these commands in a Python 3.11 environment.

```sh
python -m pip install -r requirements-v4.txt
python -X utf8 scripts/director40.py plan assets/v43/plan.json --out camera-plan.json
python -X utf8 scripts/director40.py camera assets/v43/bind.json --out checks.json
python -X utf8 scripts/director40.py report checks.json --out out/review
```

## Try the offline example

Run from the repository root with Python 3.11.

```sh
python -X utf8 scripts/director.py plan assets/v35/episode.json --out out/watch
```

Open `out/watch/电影分镜.html` to inspect the shots and English prompts. The interface and director guides are in Chinese. The example contains no generated images. Choose a new output folder for each run.

For agent use, place this folder under your agent's skills directory and invoke `$muse-drama-director`. Review the localized script and reference images before approving generation. Online generation uploads prompts and attachments and may consume credits.

See [driver setup](README.md#连接-super-muse) for the pinned upstream revision and directed-mode patch. FFmpeg and FFprobe are required for media checks. Run `python -m pytest tests -q` with pytest installed. Automated checks do not establish voice likeness or visual continuity.

Based on [Super Muse Skill](https://github.com/towardsyoung/super-muse-skill) under [MIT](LICENSE). The case index retains its [separate license](assets/casebook/UPSTREAM-LICENSE.txt). Third-party media and service access are not included.
