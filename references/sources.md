# 来源与适配说明

生成以 [Meta 视频指南](https://dev.meta.ai/docs/skills/muse-video-2-guide.md) 与 [模型接口](https://dev.meta.ai/docs/muse-video) 为准。本地网页驱动与 API 的差异见 [模式选择](muse-video-2.md)。下列公开资料用于提炼工作方法；此包独立实现检查和导出，不安装、执行或要求这些项目，也不转交第三方 API 密钥或素材。

| 方法来源 | 取用的内容 | 落点与取舍 |
|---|---|---|
| [漫剧老李](https://github.com/lixiaoxiao9888-create/manju-laoli-skill) | 玄幻尺度、角色受力、特效形态和战损 | [大场面](epic.md)、`effects` 和 `changes`。不继承 Seedance 模型选择、素材编号、三轮固定攻防或整秒切分 |
| [Open Film Skills](https://github.com/62656456/ai-film-skills) | 史诗空间、奇幻用光与武侠摄影 | `depth`、`camera` 与 `light`。按内容确定焦距和运动，保留用户指定画风 |
| [ViMax](https://github.com/HKUDS/ViMax) | 材质受光、镜头方向和场景复用 | 光源与响应成对，站位和开场状态分开。复用现有执行工具 |
| [Shuohao Skills](https://github.com/eternityspring/shuohao-skills) | 定妆派生、场景变体、开场站位、制作报告 | `from`、素材指纹、分镜页与 `place`。不使用 H3 输出格式 |
| [AI 漫剧 Skills](https://github.com/zhanghao123vip/ai-manju-skills) | 分集企划、资产分类、招式卡与后期分工 | [整季工作流](series.md)、`bible` 和 `layer`。保留旧工程 16:9 默认值，不强制对白字数 |
| [Muse Cinematic Video](https://github.com/kevintsai1202/muse-cinematic-video-skill) | 动作匹配剪辑、视差、定妆和冲击帧 | [动作](action.md) 与 `post`。不把通用模板当成已经实测的新版参数 |
| [Muse Video Prompt](https://github.com/dichenxiang/muse-video-prompt) | 分时台词、参考分工、真实解码末帧验收 | `video --check`、首中尾关键帧、真实时间戳。连续动作优先整段续接 |
| [Muse Video Generation](https://github.com/ss1111119/muse-video-generation) | 接缝、音频与修复顺序 | [验收](review.md) 的六帧对照、响度与静音测量，结果交人复核 |
| [Super Muse](https://github.com/towardsyoung/super-muse-skill) | 当前项目素材准备、生成与取回 | 只在指定对象显式提交时运行本机驱动，视频使用本地 `directed` 模式 |

外部案例只作创意参考。识别新模型的作品时，核对原帖时间、实际生成渠道、作者是否明确写出模型及原始指令。区分创作者自述、能看到的成片和工具实测。不要把根据画面反推的文字列为原始提示词。
 
## V3 采用的工作方法

- [Meta Cookbook](https://github.com/meta-models/meta-model-cookbook) 的同角色故事配方用于先定妆、后裁掉失败尾段再续拍。按 [视频参数](https://dev.meta.ai/docs/muse-video)、[视频指南](https://dev.meta.ai/docs/skills/muse-video-2-guide.md) 和 [图像指南](https://dev.meta.ai/docs/skills/image-generation) 分别处理大小写敏感的附件标签、参考用途和通道请求。
- [DirectorSKILL](https://github.com/wuwangzhang1216/DirectorSKILL) 的表演、走位、机位意图分层及 [Write Screenplay](https://github.com/egguy886/write-screenplay-skill) 的剧集节奏检查用于英文场次和时长复核。未采用其他模型的固定分段。
- [Character Anchor](https://github.com/hechucaixuanzhi/character-anchor-skill) 和 [角色一致性](https://github.com/SuCicada/muse-video-character-consistency) 用于固定特征、变体和对照帧。[Universal Video Skills](https://github.com/svenkatreddy/universal-video-skills) 的图像嵌入距离需要正反样本校准，本版只自动追踪依赖和文件变化，人物视觉验收由人或视觉模型完成。

国内短剧工具实测与选型见 [GitHub 复用记录](github32.md)。


## V3.3 导演案例索引

从 [公开案例库](https://github.com/xianyu110/awesome-muse-video-2-prompts) 的 [结构化数据](https://github.com/xianyu110/awesome-muse-video-2-prompts/blob/main/data/cases.json) 整理本地元数据与手法。[使用范围及统计](casebook33.md) 记录抽帧、文字审读与索引的区别。保留 [上游许可](../assets/casebook/UPSTREAM-LICENSE.txt) 和 [第三方来源说明](https://github.com/xianyu110/awesome-muse-video-2-prompts/blob/main/THIRD_PARTY_NOTICES.md)。

## V3.4 逐镜转绘、连续性与剪辑

下列项目仅作设计研究。本版按既有 Python 工程独立实现，本地运行，无需它们的账号或服务。

| 参考 | 对本项目的取舍 |
|---|---|
| [Drama Skills 拆解](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-breakdown/SKILL.md) 与 [剪辑](https://github.com/zenstory-ai/drama-skills/blob/main/skills/short-drama-edit/SKILL.md) | 按事件与字幕核对原剧切点，精剪用解码帧标入出点。英语表演不硬套原镜长。 |
| [Toonflow](https://github.com/HBAI-Ltd/Toonflow-app) | 参考白模走位、景别和镜头表，用已有本地预演器渲染同轴双人戏。 |
| [LumenX](https://github.com/alibaba/lumenx) | 参考角色图派生关系与版本追踪，换装绑定原角色，保持相同声音。 |
| [BigBanana](https://github.com/shuyu-labs/BigBanana-AI-Director) | 参考服装和关键帧管理思路。按[上游许可证](https://github.com/shuyu-labs/BigBanana-AI-Director/blob/main/LICENSE)区分使用范围，未纳入其代码与资源。网关参数不替代 Super Muse 规格。 |
| [ComfyUI Auto Drama](https://github.com/qiukaihui/comfyui-auto-drama/blob/main/console/batch_console.py) | 区分人数、服装、道具和手部等问题。上游某些错误会保守放行，本版缺项、服务报错和解析失败不会判通过。 |
