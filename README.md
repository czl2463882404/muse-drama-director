# Muse Drama Director · 漫剧导演

[English](README.en.md) · [下载](https://github.com/czl2463882404/muse-drama-director/releases/latest) · [制作手册](references/production35.md) · [MIT](LICENSE)

把一集中文短剧改编成英语竖屏短剧，或从原创剧本开始。用同一份工程管理对白、表演、定妆、道具状态、电影分镜和逐段生成指令。默认先出分镜，不建模。实际生成需要另装 Super Muse 并明确开拍。

## V4.4 · 提示词与表演

[下载和回滚](references/research44.md) · [导演方法](references/directing44.md) · [原创示例](assets/v44/episode.json)

用 Python 3.11 在仓库根目录执行 `python -X utf8 scripts/director.py plan assets/v44/episode.json --out out/night`。打开 `out/night/电影分镜.html`，阅读每条实际请求。示例包括一段电台对白和一场物件特写。普通提示词编译只需标准库。没有提交生成，也未通过线上对照证明画质或额度改善。

新工程在 production 中指定 `"compiler":"4.4"`。首帧与动作分开写，交互可写触发、反馈和落点，切镜或同步需求才用时间段。案例留在导演审阅。旧工程可以继续原编译路径，V4.3 打斗增强版的六阶段工具仍可单独使用。

## V4.3 摄影指导

[下载可安装版](https://github.com/czl2463882404/muse-drama-director/releases/latest) · [摄影排练与实测](references/camera43.md) · [动作参照](references/motion42.md) · [接触与后果](references/action41.md) · [整集验收](references/production40.md)

每拍设计一种主要运镜，写清起止构图、方向、焦点、表演节拍和参考图。按实际剪辑帧核对画面运动、转焦与跨镜连续性，直接从报告跳转到证据帧。沿用原驱动，默认离线。安装后在仓库根目录可完成下列示例，需 Python 3.11、FFmpeg 与 ffprobe。

```sh
python -m pip install -r requirements-v4.txt
python -X utf8 scripts/director40.py plan assets/v43/plan.json --out camera-plan.json
python -X utf8 scripts/director40.py compile assets/v43/plan.json --episode assets/v35/episode.json --out assets/v35/staged43.json
python -X utf8 scripts/director.py plan assets/v35/staged43.json --out out/camera
python -X utf8 scripts/director40.py camera assets/v43/bind.json --out checks.json
python -X utf8 scripts/director40.py report checks.json --out out/review
```

文字测试片只检查离线流程。程序用背景纹理估计画面变化，近景遮挡、切点和转焦需复核。人体、手和面部模型可选，权重另备。旧版示例如下。

## 三分钟试跑

需要 Python 3.11。把仓库放在智能体的技能目录下，目录名保留 `muse-drama-director`。也可直接从命令行运行。

```sh
git clone https://github.com/czl2463882404/muse-drama-director.git
cd muse-drama-director
python -X utf8 scripts/director.py plan assets/v35/episode.json --out out/watch
```

打开 `out/watch/电影分镜.html`。排练单显示每拍对白余量、接片方式和声样状态。首次运行只有指令，缺少图片属正常。重复试跑请用新输出目录。

## 两种工作方式

- **原剧改编** · 按[转绘手册](references/transfer32.md)从有权使用的原片拆镜，核对反转、动作与集尾，再写本地化对白。事件映射、文化判断和表演选择需要导演或智能体参与。
- **原创制作** · 从[双人短场景](assets/v35/episode.json)开始，或参考[完整英文竖屏工程](assets/v341/episode.json)。角色声线、服装和道具状态随本剧管理，支持 9:16 和 16:9。

给智能体的示例指令

> 用 $muse-drama-director 把这一集改成芝加哥背景的英语短剧。保留反转和集尾，先给我双语剧本、电影首帧指令和排练单，等我说开拍。

## 连接 Super Muse

本项目是独立扩展。视频提交依赖上游驱动的 directed 模式。以下命令从本仓库根目录执行，使用单独的上游副本。已支持 directed 的驱动无需重复打补丁。

```sh
git clone https://github.com/towardsyoung/super-muse-skill.git ../super-muse-skill
git -C ../super-muse-skill checkout d2a6625a5ad2c61357f8e774bde46e1bed2b39ad
git -C ../super-muse-skill apply ../muse-drama-director/compat/directed.patch
python ../super-muse-skill/scripts/muse_media.py video --help
python -X utf8 scripts/director.py image assets/v35/episode.json Nora --check --muse ../super-muse-skill/scripts/muse_media.py
```

按上游说明单独配置本机环境。生成会上传请求及引用附件并可能消耗额度。按集转绘需同时给出 `--submit` 和 `--greenlight`。检查实际附件、服务可用性与当地授权后再提交。不要将私有工程放入公共仓库。

## 验证和边界

- 安装 FFmpeg、FFprobe 并加入 PATH。运行 `python -m pip install -r requirements-v4.txt` 和 `python -m pytest tests -q`。可选转写和拆镜工具见[调研与依赖](references/github32.md)。
- [逐拍复核与精剪](references/continuity34.md)可检查文件、事件和剪辑范围。表演、道具外形、声线与口型仍需复核。后期放大不改变生成原片规格。
- [案例库](references/casebook33.md)只用于检索和导演手法参考。外部链接内容不随本项目授权。

## 来源与许可

本项目基于 [towardsyoung/super-muse-skill](https://github.com/towardsyoung/super-muse-skill) 扩展，保留[原始 MIT 声明](LICENSE)。新增的导演代码以 MIT 发布。案例索引来自 [xianyu110/awesome-muse-video-2-prompts](https://github.com/xianyu110/awesome-muse-video-2-prompts)，保留[其许可](assets/casebook/UPSTREAM-LICENSE.txt)。第三方模型、平台、视频与剧本的权利由各自持有人保留。
