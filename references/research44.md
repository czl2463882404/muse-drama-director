# V4.4 研究、取舍与安装

查阅于 2026-12-29。链接指向上游当前分支，摘要来自本次读取的文本，括号内为文件 Git 对象短标识。未运行第三方仓库脚本。表中许可记录针对查阅到的文件，未把网站素材和表演者纳入代码许可。

|项目和阅读位置|上游声明|进入导演判断的部分|
|---|---|---|
|[lonely-dance-lab/ai-video-guide](https://github.com/lonely-dance-lab/ai-video-guide/blob/HEAD/skills/ai-camera-director/SKILL.md)（608e0a99a）|MIT|对读 camera-moves、prompt-templates 和 troubleshooting。主运动有终点，动作快就减机位速度，按分镜判断是否需要时间段。|
|[irenerachel/fight-prompt-director](https://github.com/irenerachel/fight-prompt-director/blob/HEAD/references/fight-design.md)（a4d090fc4）|MIT|核对 SKILL 和 diagnostics。把角色想赢得的距离、道具或出口写进动作，不采用每 15 秒的固定交锋次数。|
|[kangarooking/director-skills](https://github.com/kangarooking/director-skills/blob/HEAD/emotion-performance-director/SKILL.md)（c17d80a08）|MIT|对读 action-fight-prompt 与 cinematic-asset-prompts。把掩饰和停顿变成动作。分开中立定妆与叙事首帧。|
|[RICKY556677/ai-film-skills](https://github.com/RICKY556677/ai-film-skills/blob/HEAD/skills/acting/SKILL.md)（691fcac10）|根目录未见许可证|合读 write-fight-scene-prompts。人物面对阻力时仍在争取目标，潜台词通过行为显现。|
|[LearnPrompt/awesome-seedance](https://github.com/LearnPrompt/awesome-seedance/blob/HEAD/docs/templates/en/dialogue-performance-beats.md)（bf5445f49）|MIT，逐条核对案例来源|对读 production-workflow 技能和生成脚本。说话人、语言、听者的反应要有先后。区分写好、生成、看过。|
|[ZzzAloong/fight-scene-director](https://github.com/ZzzAloong/fight-scene-director/blob/HEAD/references/examples.md)（ccc113497）|MIT（LICENSE.txt）|合读 SKILL、choreography-and-camera。码头案例先用地形安排双方路径，轨迹图只在空间难懂时附加。|
|[wangminrui2022/seedance-combat-prompt](https://github.com/wangminrui2022/seedance-combat-prompt/blob/HEAD/SKILL.md)（3b8d58cad）|MIT|区分每个人的节奏和移动习惯。动漫停帧、瞬移和密集连击不引入真人默认流程。|
|[Semonxue/awesome-video-prompts](https://github.com/Semonxue/awesome-video-prompts/blob/HEAD/content/prompts/2026-06/2061328903839342866-fight-mma-combat-seedance.md)（d73587cb7）|根目录未见许可证|查看格斗笼网案例与迁移脚本。中景建立攻防，局部交代变化，广角以环境震动证明余力。|
|[manallen/awesome-ai-video-prompts](https://github.com/manallen/awesome-ai-video-prompts/blob/HEAD/prompts/scenes/scene-04-two-person-dialogue.json)（34c8487c7）|MIT，另有 ATTRIBUTION.md|厨房争执同题多模型，结合 src/search.mjs。保留同一情绪转折、角色位置和持续环境声，按模型换表达。|
|[uniqaiapp/awesome-ai-video-prompts](https://github.com/uniqaiapp/awesome-ai-video-prompts/blob/HEAD/SKILL.md)（8c4cbf039）|内容 CC BY 4.0，代码 MIT|结合 model-notes、find.py 与音频查询样例。把模型、生成模式、证据分开，检索到案例不代表已看过视频。|
|[nicklaunches/awesome-ai-image-video-prompts](https://github.com/nicklaunches/awesome-ai-image-video-prompts/blob/HEAD/prompts/cinematic-video-prompts.md)（c033c7023）|混合许可，见下|温室慢移用具体前景和斜光显示进深。同步看了生成脚本，缩略图不作为视频证据。|
|[Serennity007/awesome-video-prompts](https://github.com/Serennity007/awesome-video-prompts/blob/HEAD/prompts/Kling/human-centric.md)（7779088f3）|MIT|仓库舞蹈案例先从小动作起势。用主动作逐渐放大取代全程高强度。|
|[songguoxs/awesome-video-prompts](https://github.com/songguoxs/awesome-video-prompts/blob/HEAD/README.md)（c0a2c7d40）|根目录未见许可证|读手势界面及雨夜对峙。手势产生的局部照明变化可以确认因果，模型正文不搬整份 JSON。|
|[xianyu110/awesome-muse-video-2-prompts](https://github.com/xianyu110/awesome-muse-video-2-prompts/blob/HEAD/README.md)（fc4410cea）|MIT，含第三方声明|对读 scripts/sync.py 和 THIRD_PARTY_NOTICES.md。雨田案例让步态、道具摆动、气息共享节拍。保留本地既有索引与声明。|
|[JuneYaooo/rea-video](https://github.com/JuneYaooo/rea-video/blob/HEAD/skills/rea-video/SKILL.md)（fd85b249d）|Apache-2.0，含 NOTICE|结合 rea_video/acting.py 和 camera.py。按实测切点回看，区分前景表演与背景位移，工具候选保留人工复核。|

本次新增提示词、代码和导演说明独立编写。已有的 Muse 索引保留 [上游 MIT 声明](../assets/casebook/UPSTREAM-LICENSE.txt) 和原始来源，索引不是完整视频库。上游 [第三方说明](https://github.com/xianyu110/awesome-muse-video-2-prompts/blob/HEAD/THIRD_PARTY_NOTICES.md) 单列各数据集。MIT 代码如另行复用，保留版权和许可。Apache 项目另附许可证、适用 NOTICE 和改动说明。CC BY 内容如改编，标明作者、来源、许可和改动。无明确许可的项目仅借鉴方法。[nicklaunches 说明](https://github.com/nicklaunches/awesome-ai-image-video-prompts/blob/HEAD/LICENSE) 将 Prompt Generator 原文、ComfyUI、Rapidata、prompts.chat、构建代码分别标为 CC BY 4.0、MIT、Apache-2.0、CC0、MIT，外部缩略图除外。未打包这些项目的代码、模板或素材。

## 进一步对照

- [Lonely 的运镜实拍帖](https://x.com/Lonely__MH/status/2130501691523084640) 用手到脸的移焦引导视线。[小洛的案例库帖](https://x.com/lwssfxhj/status/2137517437138375059) 作为检索线索，各库条数没有合并到本地。两帖均通过浏览器读到正文。
- [Runway 图生视频指南](https://help.runwayml.com/hc/en-us/articles/39789879462419-Gen-4-Video-Prompting-Guide) 提醒把变化写在视频里，逐个改变变量。[Google 视频提示词指南](https://docs.cloud.google.com/gemini/platform/models/video/video-gen-prompt-guide?hl=en) 区分摄影、主体与声音。[Qwen 工作流](https://github.com/QwenCloud/qwencloud-ai/blob/main/skills/video/qwencloud-video-generation/references/workflows.md) 强调首尾帧之间的变化。这里仅借鉴表达方法。
- [Hugging Face 上的 LTX 社区示例](https://huggingface.co/ranupthestairs/LTX/blob/main/PromptingGuide.md) 用车辆经过机位作为摇摄触发。[动作短剧创作者访谈](https://m.thepaper.cn/newsDetail_forward_33415767) 中被撞物件的变形、惯性与残片比形容力量更具体。Kling 官方页面本次未能核读，Kling 例子取自上表社区材料。未找到可据以断言 Muse 最优写法的公开官方对照实验。请求边界沿用实际安装的驱动与本地编译器。

## 如何使用

Python 3.11 下运行 `python -S scripts/director.py plan assets/v44/episode.json --out out/night`，使用未占用的目录。完整测试或可选视觉测量按 `requirements-v4.txt` 安装，另备 FFmpeg 与 ffprobe。主驱动单独安装，需支持 directed 模式。

从 [发布页](https://github.com/czl2463882404/muse-drama-director/releases/tag/v4.4.0) 下载 ZIP、同名 .sha256 及 install44.py，在三者所在目录运行 `python -X utf8 install44.py --media "../muse-media"`，其他位置替换为主驱动根目录。安装器先核对摘要，在暂存区离线预览，成功后切换子技能并打印旧目录。回退时对同一根目录运行 `python -X utf8 install44.py --media "../muse-media" --rollback "打印的旧目录"`。操作前关闭正在写入技能目录的工具，工程和账号保留在技能目录外。仅离线改稿可直接解压，以 muse-drama-director 为技能根目录。

## 旧稿兼容

已保存工程保留原编译路径。新稿由助手选择 `production.compiler` 字符串 `4.4`。旧版的自动扩展索引候选已删除，资料检索仍可手动调用。V4.4 不自动注入案例句，也不默认输出逐拍排练和分段附表。旧版专用编译与轨迹审阅仍可显式运行。
