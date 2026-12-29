# 导演案例库 V3.4

## V4.4 新稿

按实际镜头选精选方法，保留来源、画幅与证据级别。只向导演建议，明确关闭仍有效。局部抵抗、拦肩和交锋优先使用本地方法，缺乏证据时不列类比案例。以下自动写入说明仅针对历史工程。

## 什么时候用

- 收到国内短剧先核对原剧事实与每场目的。选片时，shortlist.py 从已确认的观察和转绘方案中找最多三条精选拍法。未知项不参与检索，手法不参与决定优先级。
- 英文转绘 A 线与原生 B 线编译时，在镜头和台词确定后按拍匹配。每段至多一条调度进入英文视频请求。图像设定、附件、对白、时长、事件编号与结局保持原样。中文旧工程沿用原编译方式。
- 看分镜每段“导演案例”和导演案例.md。cases.json 记录采用状态、对应拍、匹配理由、来源、候选、跨段接点、索引及手法摘要。quality.json 列出复查点。用 director.py plan 的 --baseline 对比旧 assets.json，采用的调度变化会提示复核。
- 收到“只看看案例”时直接检索。无需用户写 JSON。默认输出止于待开拍。

## 设置范围

在 production 或 clips 数组内的单段设置 casebook。字符串可直接写 auto、suggest 或 off。对象按字段覆盖上层设置，列表整体替换。

```json
{
  "casebook": {
    "mode": "auto",
    "prefer": ["77fa1cb4b1"],
    "exclude": [],
    "sampled_only": false
  }
}
```

| 选择 | 实际行为 |
|---|---|
| auto | 根据可见动作、说话人、反打、道具、情绪转折与台词余量选择手法。没有合适的拍就留空 |
| suggest | 显示建议并保留原请求，适合已锁定的分镜 |
| off | 跳过该范围的匹配和报告 |
| prefer / exclude | 只接受精选编号。优先项依然要符合动作条件，两份列表不能重叠 |
| sampled_only | 只保留做过画面抽样的五条，关闭扩展推荐 |

已指定 craft.action 或 craft.listen、复制原声、运动参考、编辑或预演的片段有相应保护。关键物件明确遮挡时，相关接触与发现提示仅供审读。检索使用双语词表和规则，得分只用于排序。遇到比喻、否定句、复杂手势需要回看。确认镜头有听者、手部或道具之后再采用对应调度。

## 原创测试《门边的座位》

在技能根目录运行。新建输出目录以保留旧稿。案例检索和脚本编译使用 Python 3.11 或以上版本的标准库。实际字幕边界测试另需带 libass 的 FFmpeg。

```powershell
python -X utf8 scripts/casebook.py stats
python -X utf8 scripts/casebook.py search "道具交接" --curated
python -X utf8 scripts/casebook.py search "dialogue" --ratio 9:16 --paired
python -X utf8 scripts/casebook.py browse --out ./导演案例库.html
python -X utf8 scripts/shortlist.py assets/v341/candidates.json --out ./选片
python -X utf8 scripts/release.py assets/v341/episode.json --out ./离线试跑
python -X utf8 scripts/subtitle_check.py ./离线试跑
```

本版用自编中文剧本演示。分镜里的“按拍排练”按时长高亮文字，无声画。实拍检视、同轴预演与精剪见 [V3.4 手册](continuity34.md)。

## 数据与更新

[上游项目](https://github.com/xianyu110/awesome-muse-video-2-prompts) 的 [数据快照](https://github.com/xianyu110/awesome-muse-video-2-prompts/blob/main/data/cases.json) 标注 2026-12-26。SHA-256 为 2f1279e0b0158e76cf75ae1a46621b3ee9b0f363d03476b5d1104cd7f08a2e98。保留 [上游许可](../assets/casebook/UPSTREAM-LICENSE.txt) 与 [第三方说明](https://github.com/xianyu110/awesome-muse-video-2-prompts/blob/main/THIRD_PARTY_NOTICES.md)。

- 1,589 条索引中 712 条有提示词，含 38 条图片提示词和 674 条视频提示词。后者中 167 条同时给出 MP4 链接，其中 62 条标为 9:16。链接后缀和画幅标签仅用于筛选，未逐条验证可播放性和尺寸。video_url 中有 211 条 WebP，剔除出 MP4 筛选。避免把 reaction、live action 直接标成打斗。
- 14 条手法经人工整理，5 条做过抽帧观察，9 条仅读提示词。抽帧不证明声画同步、模型归属或稳定复现。索引只含元数据、标签和链接。未内置原提示词、图片、视频、音频或外部执行代码。只有主动打开外链时才访问原站。
- 使用本地新快照运行 `python -X utf8 scripts/casebook.py build ./cases.json --out ./index-new.json`。检查 missing、重复编号、来源和各分组数量，再决定替换 assets/casebook/index.json。精选手法需在 methods.json 独立复核和编写。同步数据不会自动扩大可写入模型请求的范围。数据变动后同步更新统计断言和离线检索页。
