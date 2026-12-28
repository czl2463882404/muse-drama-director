# V4.3 摄影指导与验收

每拍先问观众此时应该看见什么、谁在看谁、怎样的变化需要镜头跟随。回答不清楚时先稳住机位。沿用 [V4.2 动作参照](motion42.md)、[接触和后果](action41.md) 与 [整集制作](production40.md)。新功能用 OpenCV 和 NumPy 在 CPU 上工作，不下载模型。外接 Muse 驱动和 Profile 管理保持原样。

## 离线试跑

在技能根目录运行，Python 3.11，FFmpeg 和 ffprobe 在 PATH，依赖见 requirements-v4.txt。命令输出路径必须是新名字。路径相对当前工作目录。第一组使用已经核对的原创剧本，只有指令，没有演员照片。

```powershell
python -X utf8 scripts/director40.py plan assets/v43/plan.json --out camera-plan.json
python -X utf8 scripts/director40.py compile assets/v43/plan.json --episode assets/v35/episode.json --out assets/v35/staged43.json
python -X utf8 scripts/director.py plan assets/v35/staged43.json --out rehearsal43
```

看 camera-plan.json 中的 camera、segments、issues 和 pending，再打开 rehearsal43/电影分镜.html。A 拍检查接触，B 拍从反打缓推到听者反应，下一镜转焦到划痕。首帧用 opening_camera 确定初始景别和焦点。视频用 camera 写运动、收尾和相对拍头的节拍。原有 shot 或 still 仍须写清起始状态，别提前透露结果。

第二组演示片源校验和验收页跳帧。随包的文字测试片只验证管线，不能评价演员表演。

```powershell
python -X utf8 scripts/director40.py camera assets/v43/bind.json --out measured43.json
python -X utf8 scripts/director40.py report measured43.json --out review43
```

打开 review43/index.html 的“摄影指导与实片测量”。按钮按成片帧号定位，异常会进入原有问题列表。检查前、中、后和特定事件帧。接受摄影异常时写下画面依据，下载审片记录后用原有 review 命令验证版本和签收。换片需重新绑定并生成报告。

## 给新剧排练

1. 读原片时先按实际切点和叙事意图记录机位。运行 `python scripts/director40.py draft episode.json --out draft43.json`。draft 生成候选镜头，未知主体和焦点留空。由导演助手逐项填写原有 verified、source、basis 和 lens。实拍观察用 visual 加 evidence，禁止把候选值直接改成已核。
2. 固定每场戏的 A 侧、B 侧、左右方向、光源、空间地标。正反打保持在同侧，演员视线相接。要过轴先展示中性机位或明确可见的过渡。连续动作保留同一末帧、主体移动方向、镜头方向和速度等级。相邻拍用 continue 时受保护，不能用突然反打掩盖未完成的动作。
3. 先确定一拍的主要运动，再写主体行为、环境变化和声音。复杂抓握先给双手和障碍同框，接触期间保持清晰。只有观众看到受力后才转焦或切听者。快速对打避免机位和人物同时高速运动。对白可把同场多拍合入最长 30 秒的请求，需切换机位时在剧本标 cut。按实际动作落稳点拆分。plan 给出建议，reflow 默认为 false，已有绑定和正式改编沿用原时间轴，不自动改档。
4. 用计划中的案例建议核对选法。camera_examples 为 true 时每拍按目的、运镜和画幅检索至多两条本地精选案例。examples 只给 ID、标题和匹配词。sampled 代表抽帧，prompt 代表看过提示词。相同画幅没有匹配项允许留空。不要照抄演员、服装和事件。该检索不会添加外部附件。旧版 casebook 的独立开关仍生效。
5. 运行 plan，处理 pending、issues 和超长段。运行 compile 在原稿旁另存，检查实际 .muse.txt 和首帧请求。旧工程使用原入口仍可运行。显式三维预演不叠加第二套摄影指令。授权和提交沿用原流程。
6. 对真实成片，用 [绑定示例](../assets/v43/bind.json) 的 project 指向整集配置，plan 指向已核分拍表，ranges 逐条指定 id、bind、first、end。bind 是原稿片段 ID 和从 1 起算的拍号。first 与 end 为成片从 0 开始的帧号，含头不含尾。按实拍切点细分，支持同一拍绑定多个不同实片区间。每段最长 30 秒。先执行 camera 再 report。保留原稿、动作证据和修复版本。局部修复后重新检测前后镜。

## 摄影字段

参看 [完整样例](../assets/v43/plan.json)。模型可见的自由文本使用英文，内部依据可用中文。checked=true 还要有非空 basis。既有机位描述只有与原稿 original_camera 一致才会保留。旧运镜与新运动冲突时，将要保留的构图写入 open，明确 replace_camera=true。不能同时叠加 craft.move。

| 字段 | 选择与写法 |
|---|---|
| goal | orient 交代空间，follow 跟随，pressure 压迫，release 疏离，reaction 听者，reveal 揭示，contact 接触，dialogue 对白 |
| subject / focus | 画面主体与初始焦点分开写，避开笼统情绪词 |
| move | fixed、push、pull、pan_left、pan_right、tilt_up、tilt_down、track_left、track_right、follow、lead、arc_left、arc_right、rise、descend、roll_cw、roll_ccw 中选一项 |
| height | floor、knee、waist、chest、eye、high、overhead |
| start / end | extreme wide、wide、full、medium wide、medium、medium close、close、detail |
| speed / distance | fixed 配 still。移动镜头选 slow、steady、fast。可用 distance 说明实际位移或终点地标，米数属于拍摄意图 |
| axis / travel | 机位侧别为 A、B 或 neutral。主体屏幕方向为 left、right、toward、away 或 none |
| link | scene 建立场景，cut 独立切镜，reverse 反打，continue 动作续拍，bridge 过渡。bridge 另写同名英文字段说明依据 |
| open / close / environment | 初始构图、收尾构图和可见环境变化均可选 |
| peak | at 为拍内秒数，cue 写一项可见表演，如指尖停住、下颌收紧。画外音保留闭口 |
| rack | to、at、duration 指定转焦目标、起点和时长。接触中转焦另写 bridge 说明怎样保持受力点可见 |
| anchors / references | anchors 列现有 refs 中的资产名。可在 references 按 front、profile、wardrobe、detail、place 指定正脸、侧脸、服装、局部、场景。正侧面用 character 或 face，衣着用 character 或 style，细节用 prop 或 style，场景用 place。按景别选图，仍需人工认人和核图。自动首帧沿用 visible_refs |
| forbid / avoid | forbid 用运镜枚举，avoid 记录可见的禁忌，如遮住接触位置、额外手指或多出人物 |

## 实测边界

- V4.3 按匹配成片 SHA-256 的实帧读取视频。可用 exclude 列表屏蔽前景人物。每个选区为归一化左、上、右、下四个坐标。短边遮挡和纹理不足时优先选真正静止的建筑边缘。无法建立稳定背景时不要判断运动方向。
- 双向光流加稳健仿射拟合，需至少五个有效帧对、65% 覆盖以及边缘三个象限有支持点。镜内切点或闪光可能使运动统计失效。dx、dy 是相对宽高的背景漂移，右下为正。zoom 是累计对数缩放，roll 是画面顺时针角度。横摇的背景方向与镜头相反。约 2.5% 移动或 3 度旋转才作方向提示。净位移和总路程之比不足 0.45 时方向留审。固定机位会检查中途漂移，即使末帧已经回到原处。
- 转焦需另在 ranges 提供 focus_regions 两个固定选区，分别框原焦点和目标。比较各区自身清晰度变化，要求持续并一降一升。目标离开选区、曝光变化、纹理不足或模糊均应复看。observed_peak 与 basis 由看片者给出，程序计算与 peak.at 的时差，超过 200 毫秒提示重看。没有标注则留审。
- 二维影像无法直接证明镜头的物理移动距离、焦距、真实接触或演员情绪。光流可能受演员、遮挡和景深影响，跟拍和弧线还需结合主体轨迹检查。景别、轴线、视线和道具归属均需看实片。无告警不等于签收。

## 方法与许可

摄影目的和单一主运镜参考 [Lonely 的文章](https://x.com/Lonely__MH/status/2130501691523084640) 和 [ai-camera-director](https://github.com/lonely-dance-lab/ai-video-guide/tree/main/skills/ai-camera-director)。该仓库使用 MIT。本版自行实现，未复制其模板或接入 Renoise。

[第二篇帖子](https://x.com/lwssfxhj/status/2137517437138375059) 的六个来源用于调研，未导入提示词或媒体。按任务和模型区分案例，保留证据等级。引用内容前单独检查来源。

- [Semonxue](https://github.com/Semonxue/awesome-video-prompts) 与 [songguoxs](https://github.com/songguoxs/awesome-video-prompts) 根目录未见许可证，仅作查阅。
- [manallen](https://github.com/manallen/awesome-ai-video-prompts/blob/main/ATTRIBUTION.md) 区分原创与外部条目的来源。[nicklaunches](https://github.com/nicklaunches/awesome-ai-image-video-prompts/blob/main/LICENSE) 按条目来源区分许可。
- [UniqAI](https://github.com/uniqaiapp/awesome-ai-video-prompts) 数据文档与程序分用 CC BY 4.0 和 MIT。[Serennity007](https://github.com/Serennity007/awesome-video-prompts/blob/main/LICENSE) 仓库标注 MIT。现有本地索引来源见[案例库](casebook33.md)。
