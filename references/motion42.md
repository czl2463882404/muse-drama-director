# 动作参照和实拍验收 · V4.2

V4.1 的[接触与后果](action41.md)负责说明动作因果，V4.2 增加运动测量、参考视频和成片对照。典型顺序为原速观察、逐镜测量、人工选人、静音示范、试拍、按阶段比对、补拍或改剪、整集复检。只给提示词或单张图时不虚构原片测量值。使用同一角色资产、服装状态、空间轴线和英文对白约束。

## 安装和本地自检

在已有 muse-media 下安装本技能。使用 Python 3.11、FFmpeg 和 ffprobe，FFmpeg 需支持 libx264。沿用已安装的 OpenCV，避免在同一环境叠装多种发行包。以下命令在子技能目录执行，示例不联网。路径相对运行时工作目录，文件用 UTF-8。输出目录使用新名字，只有 analyse 可续跑同一组测量，batch 使用同一任务目录恢复。

```powershell
python -X utf8 scripts/director42.py analyse assets/v42/example.json --out demo42
python -m pytest tests -q -p no:cacheprovider
```

轻量层按 [V4 安装说明](upgrade40.md) 配好 requirements-v4.txt 即可。无人物模型时照常测背景、跟选区、出报告，人物数据留空。增强层建议另建虚拟环境，装兼容的 mediapipe 和单一 OpenCV 发行包。本机实测 Python 3.11、MediaPipe 1.5.0、OpenCV 5.0.0、NumPy 2.4.6。模型按需独立存放，无自动下载。使用 CPU，limit 默认 2 人、最多 6 人，手部上限 6。先测一个短镜头。

- [身体](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker) 使用 [Pose Lite](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task)，保留可见的 21 个关节点子集。肩、肘、膝角度按原画幅宽高比计算。
- [手部](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) 使用 [Hand](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task)，记录 21 点和侧别提示。演员左右、画面左右和镜像需逐一核对。
- [面部](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker) 使用 [Face](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task)，记录 15 个标志点、眉眼口部系数及鼻尖相对两眼的转头线索。不能推断真实情绪或精确口型同步。
- [MediaPipe 源码许可](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE) 为 Apache-2.0。模型、运行库和素材各自核对发行条件。技能不附第三方权重、服务凭据、业务素材或运行环境。其余候选项目见[技术选型](research40.md)。
- [Muse Video 文档](https://dev.meta.ai/docs/muse-video) 和 [Video 2 指南](https://dev.meta.ai/docs/skills/muse-video-2-guide.md) 用于核对视频参照和时长。本技能按 4–30 秒整数、24 fps 组织静音参考。骨架以普通视频附件传递，模型可以偏离示范。无需 3D、扩散模型或显存常驻。

## 测量并核对角色

```json
{"source":"original.mp4","rea":"rea-timing","select":["01"],"limit":2,
 "models":{"body":"models/pose.task","face":"models/face.task","hand":"models/hand.task"}}
```

保存为 source.json，运行 `python scripts/director42.py analyse source.json --out source-book`。去掉 select 跑全片，保留拆镜编号前导零。没有 rea 时删除该字段，用本地突变候选或明确写 `"shots":[{"id":"01","first":0,"end":72}]`。实帧从零开始，区间含头不含尾。建议先统一为恒帧率，变帧率素材先复查时间戳。可选 source_cache 必须匹配片源。selection.json 绑定文件和模型哈希、范围与人数，逐镜写入后可续跑。换算法或修正边界另建目录。

catalogue.json 的 coverage 是单条最完整轨迹的出现占比，usable 排除身份歧义帧。逐轨细节在 shot-01.json。单镜内按相邻地标和大小分配编号，交叉、被挡、再入画或切反打都要重新认人。65% 只用于筛选。身体够用不代表手够用。逐镜标注起始状态、首次可见接触、力向、对方反应、解除、下一镜可见后果。选择关键特写时先往前后各看一镜，区分伸向、已握住、维持和松开。原片中途切入时只记录可见时长。

遮挡道具、手指、锁链或栏杆可在同一镜中人工选区。示例 follow.json 使用左、上、右、下归一化坐标。

```json
{"source":"original.mp4","analysis":"source-book/shot-01.json","id":"ring","basis":"目视确认戒指及指节",
 "seeds":[{"frame":3,"box":[0.28,0.36,0.42,0.46]}]}
```

`python scripts/director42.py follow follow.json --out ring.json`。双向光流丢点后停止，需下一条 seed 恢复。检查 regions 中 lost 和实际跟踪画面，选区点只表示平移。多物件可把上次另存的 JSON 作为下次 analysis。相邻二维轨迹不能证明真正接触或头部穿过栏杆。继续用 [V4.1 的 rails 和 hands](action41.md) 核对前景栏杆连续、手腕与头肩归属。无法观察时保留待核。

## 编排静音参考和试拍

```json
{"source":"original.mp4","analysis":"source-book/shot-01.json","tracks":["body1"],"first":0,"end":72,"seconds":4,"ratio":"9:16"}
```

保存为 guide.json。轨迹编号和起止取自实测。运行 `python scripts/director42.py guide guide.json --out ref01`。默认在黑底上绘制 1–6 条轨迹，低覆盖退回复核。只在首尾留余量，不拉长有效动作。核对 motion.mp4 和 guide.json 的 active、source_frames、ambiguous、blanks。未测部位不插值。歧义帧可能画出错误对象，必要时拆镜。背景速度、旋转、缩放来自遮去主体后的二维光流与稳健拟合，近景和闪光会干扰。核对 timing_hint 的站位、滚转与表情峰值后再写入英文 timing，英文说话节奏优先匹配口型，保留听者反应和原片情绪拐点。

看完整条示范，复制清单为 ref01/approved.json，写 reviewed 为 true 和具体 basis，存在空白或歧义还要写 gap_review。默认只外发已确认的静音线稿和本剧参考。实拍像素仅在用户明确允许时另选 mode 为 clip、去掉 tracks，guide 和 bind 对应行都须设置 allow_source_pixels 为 true，batch 提交时另加 --allow-source-pixels。其他入口也须遵守相同授权，勿以通用附件绕过。

```json
{"episode":"episode.json","bindings":[{"id":"A","video":"ref01/motion.mp4","manifest":"ref01/approved.json",
 "subjects":{"body1":"Nora"},"timing":"She stops at the doorway before turning her head."}]}
```

保存为 bind.json。示例 A 需为本剧独立 4 秒新拍并含 Nora 人物参考。每条轨迹对应本拍已核定的演员。实拍像素模式用英文人物描述作为 subjects 的键。运行 `python scripts/director42.py bind bind.json --out staged.json`，在同目录另存工程，不覆盖实帧续拍或既有动作。正式锁定改编项目在草稿登记 motion 和 video_ref，重新编译并走原导演入口。试拍配置 batch.json 如下。

```json
{"episode":"staged.json","ids":["A"],"approvals":{"A":"ref01/approved.json"},"parallel":2}
```

```powershell
python scripts/director42.py batch batch.json --out jobs
python scripts/director42.py status jobs
```

首行仅预检。已获开拍授权才在该行加 --submit --greenlight。沿用父驱动，按启用、鉴权、占用、冷却和可见周额度过滤，再按 24 小时视频数和上次使用排序。缺失额度信息不代表有额度。并行 1–3 路。deferred 等空闲后在同目录重跑，no_profile 暂停，failed 和 unknown 先核原任务。按提示与附件内容签名去重，不自动换号重试。中断遗留 dispatch.lock 时先核写入进程、票据、原驱动任务和成品，确认无提交进行才移走锁。任务目录含账号与本地路径，不打入技能包。

## 比较和复测

对同一动作的真实成片再 analyse。按演员绑定原、目标轨迹和同一阶段，不能用镜号直接等同。示例两个区间均包含标注段。

```json
{"pairs":[{"label":"停步和转身","source":"original.mp4","source_analysis":"source-book/shot-01.json",
 "target":"take.mp4","target_analysis":"take-book/shot-01.json","source_track":"body1","target_track":"body1",
 "source_range":[0,72],"target_range":[8,80],"anchors":[[32,41]],
 "events":[{"name":"停步","source":32,"source_end":46,"target":41,"target_end":52,"basis":"双脚停止前移至肩膀开始转动"}]}]}
```

运行 `python scripts/director42.py compare pairs.json --out review`，本地打开 review/index.html，逐帧 JSON 保留原片帧率，静音预览按 24 fps 采样。原速听辨使用完整 [V4 验收页](production40.md)。正式报告项目的 motion_pairs 取上述 pairs 数组，source 和 target 使用项目实际片源与成片，报告会核对哈希。原片和目标必须同类轨迹、相近画幅。手部可用 point 为 8 选食指尖，默认腕部。人物身体默认鼻尖，也可用 shoulders。anchors 必须双向递增，只影响显示对齐。events 的时间差按实际秒数计算，正值为目标偏晚或偏长。目标未见省略 target 和 target_end。持续事件须提供目视依据。默认 120 毫秒容差可用 tolerance 秒数调整。

位置误差为横纵分别除以宽高后的欧氏距离，关节角误差只统计双方同时能看到的部位。位置重叠不足 65% 隐藏汇总，低样本、高歧义、机位差异、表情峰值偏移或事件倒序均应复看。检查逐关节样本数，不能按一个误差给整集打分。修复先选合适的动作阶段和切点，再修声画或短拍。换片后重测目标、更新标注与音效卡点、复看上下游并重新运行 report 和 repair。旧片证据不沿用。
