# V3.4 英语项目制作手册

新项目请配合 [编剧、选角与实拍复核](studio.md)。

国内成片优先读 [按集转绘](transfer32.md)，不要沿用旧作品资产。Python 3.11，常规编译只用标准库。以 PowerShell 为例，在本机任意工作目录运行下列离线命令，输出目录须为新目录。

```powershell
$D = "$HOME/.agents/skills/muse-media/skills/muse-drama-director"
python -X utf8 "$D/scripts/release.py" ./Pilot/episode.json --out ./Pilot/v1
python -X utf8 "$D/scripts/subtitle_check.py" ./Pilot/v1
python -X utf8 "$D/scripts/director.py" plan ./Pilot/episode.json --baseline ./Pilot/v1/assets.json
```

单独解压技能时把 D 指向解压的技能根目录。预演需 numpy、numba、FFmpeg，字幕实测需 FFmpeg 含 libass。竖屏去掉 --reference 另存 watch.mp4 得 1080×1920 观看版；上传只用 720×1280 的参考版。横屏预演 1280×720。API 规格与网页行为分别验证，后期交付目标竖版 1080×1920、横版 1920×1080。按实测标注源尺寸、重构图及放大，勿称原生高清。

## 配置与输出

- 延用 [V2 编排](production.md) 的 clips、beats、ratio 和 [共享设定](series.md)。海外英语版顶层写 locale，如 en-US、en-GB、en-CA 或 en-AU。中文旧项目直接用 director.py。新建 TikTok 默认 9:16，其他沿用 16:9。显式写入工程。production.market 是发行地，genre 是题材，direction 是英文摄影与表演指令，style 独立选择美术，platform 为 tiktok 或 youtube。切换画风只改 style，look 与角色 draw 避免重复写媒介，校对光线及派生图。production.style 会重建 style_prompt。
- 按样例完整提供 route、seconds、episodes、hook、conflict、cliffhanger、rights、publish。英文片名、标签、两版不同封面描述和 ai_disclosure=true 供发布前检查。脚本只筛有限示例词及 production.review_terms 自定义词表，另核对未成年人、名人、商标、声音肖像、音乐许可和原片地域期限。声明不构成权利证明，遇到具体法规查主管机关原文和适用地，不按过期阈值自动定级。
- 分镜.html 中视频仅代表所绑参考片。manifest.json 包含中文内部字段和本机路径，移动项目后从 episode.json 重新编译。交给模型的只有 .muse.txt 与排序后的附件。缺图、缺声样可出草稿，完整素材才做 plan --strict 和对应对象 --check。用 --baseline 比上版 assets.json，定妆变化后重审所有派生图。状态交接只在看过成片后确认 next-opening.json。
- 每个 beat.end 为段内累计时刻。说话用 speaker、line、accent、delivery，voice 指向声样，offscreen 指画外音，zh 只给导演。wpm 默认 145，慢语可试 110，急促可试 165。pause 为额外停顿秒，标点不自动加时。数字缩写先转成实际读法。超时先删解释，再挪动作或调时长。English.srt、English.ass 和对白.md 用排练时点，成片按录音重排。ASS 竖版左右留 90/200、底留 510 像素，为团队预留值。subtitle_check 用当前字体实测白字范围，描边和平台浮层还要在真机看。
- 有本地 Whisper 词级结果时用 `python scripts/speech.py 发行/dialogue.json --asr words.json`。格式如 `{"words":[{"word":"Wait","start":0.2,"end":0.7,"speaker":"Lena"}]}`，也读 segments 下的 words。可选用已装 openai-whisper 和可信离线权重，以 `--media final.mp4 --weights local.pt` 代替 --asr。无说话人标签时不判断声源；先将分离出的标签人工映射成角色名。连续重复词、口音和低音量会误匹配。对差异行逐句回听，再按 [声画复核](review.md) 测静音、响度、接缝和口型。无实片不得报通过。
- publish.json 生成 TikTok 贴文、两版封面指令、TTDC 合作摘要及 YouTube 复用计划。TTDC 仅作为合作线索，提交前核实当前准入、地区、独家窗口及交付规范。竖转横逐镜重构双人站位，重做字幕，合集按最终剪辑调整章节和重复片头。默认 Super Muse 网页渠道，不计价、不调用 API。用 [记录工具](feedback.md) 的 ab 事件单独记录实验，同一受众和时间窗只换一个变量，对比首三秒、完播、分享及追更，样本不足不推断因果。

## A 线从原片到转绘

新转绘按 [转绘手册](transfer32.md) 逐集处理。既有 V3 的自由重排项目仍可编译，禁止将其中的重排方式默认用于新片。原创 B 线使用 [编剧与本地化](writers.md)。
