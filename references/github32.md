# 国内短剧转欧美版 · GitHub 复用结论

检索日期 2026-12-26。初筛 37 个仓库，重点查看技能文件、实现和依赖。选型把本地运行过、读过源码和仅看项目说明分开。许可证列记录仓库说明，单独分发的权重、素材和依赖另查各自条款。

## 优先采用的组合

| 项目 | 核对范围 | 接入方式和限制 |
|---|---|---|
| [BCC 包拆拆](https://github.com/aixlb/bcc) · MIT | [切镜实现](https://github.com/aixlb/bcc/blob/main/packages/bcc-core/src/services/smart-cut.ts)、[分镜接口](https://github.com/aixlb/bcc/blob/main/skills/bcc/references/storyboard.md)及本地 CLI | 已实测 shots。以可信本地 bcc.cjs 和现有 FFmpeg、FFprobe 为可选输入，使用隔离的工作目录。跳过长镜补采样点，按原始时间戳对齐。其接口不负责判断人物内心和情节。未调用云端生成管线。 |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) · BSD-3-Clause | [0.7.4 自适应检测器](https://github.com/Breakthrough/PySceneDetect/blob/v0.7.4/scenedetect/detectors/adaptive_detector.py) | 使用官方 wheel 做隔离实测。局部帧差有助于识别色相变化。比较模式用 7 帧最小间隔，这个参数随帧率和剪辑密度调整。 |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · MIT | 本地 1.2.1，多语种 medium，CPU int8 | 已实测无字幕中文语音，记录词级时点与识别置信度。优先读取已有字幕，禁止自动下载权重。静音、多人重叠和方言要复听。 |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) · Apache-2.0 | 本机 rapidocr-onnxruntime 1.4.4 | 已实测抽样文字识别。仅作为人名、硬字幕、屏幕道具的旁证，画面文字不自动写进对白。 |
| [艾玛短剧](https://github.com/adoria111/emma-screenwriting-skills) · MIT | 读过 [海外选题](https://github.com/adoria111/emma-screenwriting-skills/blob/main/skills/em-overseas-genre/SKILL.md)、[逻辑链](https://github.com/adoria111/emma-screenwriting-skills/blob/main/skills/em-logic-chain/SKILL.md)、[美国本土化](https://github.com/adoria111/emma-screenwriting-skills/blob/main/skills/em-us-localization/SKILL.md)、[北美对白](https://github.com/adoria111/emma-screenwriting-skills/blob/main/skills/drama-dialogue-localizer/SKILL.md)及改编、集尾和英文打磨等共八个模块 | 用于梳理人物目的、社会前提、秘密揭露顺序和剧尾疑问。只取方法。本项目锁原集号和原故事，禁止为了增加反转更改结局。 |
| [Zenstory Drama Skills](https://github.com/zenstory-ai/drama-skills) · MIT | [短剧拆解](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-breakdown/SKILL.md)、[审查规则](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-review/SKILL.md)及其核查表 | 按来源、审读、改编和生成分别存档。原片人名和证据不会当成目标图像附件。交付前对照原台词、动作、揭示时点和跨镜状态。 |

## 哪些项目暂时只作为比较材料

| 项目 | 原因 |
|---|---|
| [AnimeDialog](https://github.com/Phoenixxx1443/AnimeDialog) | Windows 本地说话人建议、原稿和修订分离值得借鉴。需要另外的模型和桌面组件。未安装或跑分。 |
| [FunASR](https://github.com/modelscope/FunASR)、[WhisperX](https://github.com/m-bain/whisperX)、[screenplay-align](https://github.com/donniewp/screenplay-align) | 可继续试验分说话人和剧本对齐。声音簇不能直接等同角色。最后一个项目主要解决已有剧本与视频对齐，不能假设每集都有底稿。 |
| [视频硬字幕提取](https://github.com/YaoFANGUK/video-subtitle-extractor) | 无软字幕且对白密集时值得另测。当前仅有抽帧 OCR，不承诺逐帧硬字幕还原。 |
| [VideoLingo](https://github.com/Huanshere/VideoLingo)、[LLM-Subtrans](https://github.com/machinewrapped/llm-subtrans) | 可研究术语表、句段衔接和译文校准，无法单独处理场次、道具和社会关系。 |
| [native-west-drama](https://github.com/cocofeel/native-west-drama)、[Write Screenplay](https://github.com/egguy886/write-screenplay-skill)、[short-drama](https://github.com/0xsline/short-drama) | 适合角色声音和英文剧本审读，主题开发与固定篇幅要求不能覆盖本项目原片。 |
| [rea-toon](https://github.com/JuneYaooo/rea-toon/blob/main/LICENSE)、[video-master](https://github.com/ai-creative-coder/video-master) | 前者仓库列非商业许可，后者为 AGPL-3.0 且提示词面向其他视频工具。没有将代码或素材纳入包中。 |
| [CineSleuth](https://github.com/LycheeAILab/cine-sleuth)、[parse_video](https://github.com/XztCloud/parse_video)、[filmlyzer](https://github.com/yamleric/filmlyzer) | 分镜与语音对照方式值得参考，其完整分析路线涉及模型服务、账号或密钥。本版无需这些服务。 |

## 实验记录

1. 用全新生成的 12 秒、24 fps 纯色运动块，埋入五个硬切、一个单帧闪白和一次横向擦除。硬切时点为 2、4、6、8、8.5 秒。第 3 秒闪白，擦除以第 10 秒为中心，单独统计。
2. BCC smart 找到其中四个硬切，漏第 6 秒，并在 3.03 与 10.33 秒给出候选。PySceneDetect 默认自适应模式漏 8.5 秒，缩短最小镜长到 7 帧后找齐五个硬切，但仍把 3 秒判成切镜。两者均不能独立充当剧情场次表。
3. compare 合并原始显示时间相邻两帧内不同检测器的命中，复查瞬时亮度峰值和前后构图。在这个测试里保留五个硬切，第 3 秒提示闪白，第 6 秒提示单路命中。第 10.33 秒为过渡候选，不等于擦除的起点。没有用该测试推算实际短剧准确率。
4. 单独用本机系统中文语音合成三句全新短句，离线 ASR 找到三段，文字为繁体，标点有差异。另用三张新排中文测试字卡做 OCR，末句全角问号被识别成半角问号。没有用真人口音、吵架、背景音乐或复杂遮挡替代验证。
5. 《暗针》为新编六场文字测试片，非正式选片。60 秒、12 条中文对白、5 个换场，比较模式三路均找到 5 处，抽取 37 个画面。改编由当前助手读片和编写英文，脚本做时间、来源、角色和事件顺序校验。英文目标 62 秒，尚未生成演员或成片。

仓库浏览与运行范围不同。可选组件只在隔离目录试用，技能包不携带第三方程序、账号、密钥、权重或任何旧剧资产。

