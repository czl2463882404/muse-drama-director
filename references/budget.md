# 季预算、实耗和 A/B 反馈

在技能目录运行。所有命令只读写本地文件。每季一个账本，费率文件放进项目，随预算留档。

```powershell
Copy-Item assets/rates.json .\pilot-rates.json
python -X utf8 scripts/budget.py estimate ./episode.json --rates pilot-rates.json
python -X utf8 scripts/budget.py log pilot.db event.json
python -X utf8 scripts/budget.py summary pilot.db
```

## 估价口径

按 [Meta Model API 官方标准价](https://dev.meta.ai/docs/pricing-rate-limits)（2026-12-26 核对）计算。Muse Video 2 请求的输出与上传的视频各 $0.08/秒，含音轨与参考图片。剪辑、动作、预演、续拍所传的视频都计输入。Muse Image 1/2 成功返回每张 $0.01。执行前复核单价、日期、账单口径，更新副本的 api_usd、checked 与 source。Super Muse 网页额度单独看账户实耗，脚本不登录、不换算额度、不提交请求。

- 分拍 end 为段内累计秒，逐段取末拍相加。与 production.seconds 不符会报错。剪掉的尾帧也耗生成秒。转绘线 A 从 production.remake.segments 中累加 video_ref 为 true 的实际上传裁片长度。同一视频跨请求反复附加，每次计费。仅作导演参考、没有上传的材料不计入。
- 在 production.input_seconds_by_clip 写每个请求的**总输入秒数**，如 `{"P03":8}`。同名费率字段可临时覆盖，均优先于转绘区间。若实际传整段，填整段长度。带 source 的请求缺秒数时，missing_inputs 指出编号，known_season_usd 仅为已知部分，完整报价与利润缺省。
- production.episodes 缺省为 1。默认等长、参考量相同。费率根级可加 season_input_seconds 指明全季首轮视频输入秒数，包含本集，重跑另算。季视频费 =（本集生成秒 × 集数 × 输出价 + 季输入秒 × 输入价）×（1 + retry）。retry 为重跑秒数相对首轮的比值，允许超过 1。废片占总生成秒数的估算为 retry ÷（1 + retry），不再重复加价。
- A/B 各自调整季资产 images_season（含备选返回图）、配音 voice_usd（整季固定）和 tts_chars_sec × 成片秒数 × tts_usd_1k ÷ 1000（按量）、工时与单价、音乐、封面、工具和授权费。各费率均为当地预算假设，第三方 TTS 需按实际报价修改。纯原生对白将两项外配清零。post_hours_episode 为每集追加工时，其余工时按全季。单集试片也要改整季固定项，避免套入长季工时。
- breakdown_usd、season_usd 为含工时的整季口径，episode_usd 为均摊。paid_labor_share 为实付工时金额占比，默认 0（全自有）。cash_usd 扣除未支付的机会成本，cash_cny 使用自填 cny_per_usd。其余成本假定全额现金支付。中间步骤保留精度，各汇总独立舍入。
- 费率根级 limits 例 `{"cash_cny":2500,"video_usd":110,"season_usd":700}`，还支持 cash_usd。非空时整体替代默认。仅 B 线 12 × 75 秒默认使用 pilot_limits，可将其设为 {} 关闭。over 先改方案，incomplete 先补时长，within 仍需核实网页额度和实际授权。比较只供决策，未接管提交命令。
- scenario 为整季敏感性试算，收入 = views × qualified_share × rpm_usd ÷ 1000 + other_net_usd。未确认资格将计费占比置零。默认不计 TTDC、订阅及其他平台收入，有确定依据再录入净额。保本播放只靠广告，倍数用次除以次，修正本地 11 表 A 线第 24 行、B 线第 21 行把万次除以次的问题。零分母返回 null。

## 试播季复算

11 表 B 线中性假设为 38 小时 × ¥75、封面与工具 ¥600。12 号执行计划另按 60–80 小时、封面与工具 ¥500 编制。对比时使用同一套工时和支出。以下均按 11 表不外付工时、重跑 50% 估算，视频上限来自 12 号计划。

|12 集 × 75 秒|视频 USD|现金 USD|含工时 USD|
|---|---:|---:|---:|
|无输入视频，复算 11 表|108.00|251.65|653.05|
|仅首集传 8 秒预演|108.96|252.61|654.01|
|每集均传 8 秒预演|119.52|263.17|664.57|

主例默认第三行，超过视频上限 $9.52，现金 ¥1868.47 仍在 ¥2500 以内。若只在首集上传预演，在费率副本加入 `"season_input_seconds": 8`，余集规划也须同步取消视频输入。输入量减少会改变运动约束，先复核机位和走位。不要为了过预算只改表。

## 实际和反馈

每次把一条 JSON 写入 event.json 并执行 log。以下数字均为格式演示，不是项目实耗。id 使用唯一单据号或观测批次号，重复写入会拒绝。数据库自动记录 UTC 时间。实耗按集和渠道聚合，实付美元与网页额度分别统计。未知金额留空，不把零当成已核实支出。只有实际收到的扣费凭证才填 usd。

```json
{"id":"demo-001","kind":"actual","episode":"EP01","channel":"web","category":"video","credits":12,"input_sec":8,"output_sec":8,"note":"P03 take 1"}
```

channel 可填 web、api、other。只有 web 允许 credits。category 可分 video、image、voice、music、post 等，images 记返回张数。保留全部原单据，分集检查重跑、废片原因与实际支出。超过预算先复查高成本镜头和重复上传的整段视频。

```json
{"id":"hook-a-48h","kind":"ab","episode":"EP01","experiment":"US-hook-48h","variant":"A","label":"Open on the ring","views":1000,"held3":610,"completed":250,"shares":16,"follows":13}
```

再记录同实验 B 版，改 id、variant、label 和各项计数。单次只比较封面、标题或首三秒中的一项，控制地区、渠道、流量来源与观察窗。按集、实验和版本累加互不重叠的批次，禁止重复记累计快照。summary 给出加权留存、完播、分享、关注率和 B 减 A 的三秒留存百分点差。两组成功和失败各至少 10 次才显示近似 95% 区间。区间依赖独立随机样本，算法推荐流量只能描述差异。首三秒流失先重剪开场，留存高而完播低先压中段，分享低先看结尾是否有值得讨论的选择，再用新实验编号复测。


## 发行反馈


每季用单独的本地 SQLite 文件。不访问平台或账号。以同一集、同一时间窗和同一受众定义比较两版，单独换封面或前三秒。明确记录流量来源和观察时长，首批自然流量不等于随机分流。

下面是格式演示数据。实际记录用后台读数替换，事件 id 唯一，不要把两次累计快照相加。

```json
{"id":"pilot-a-48h","kind":"ab","episode":"EP01","experiment":"cover-us-48h","variant":"A","label":"Face","views":500,"held3":300,"completed":125,"shares":8,"follows":5}
```

将单条记录保存为 event.json。沿用本地账本的 ab 记录功能，第二版更换 id、variant、label 和观测数值。两个版本共用 experiment。

```powershell
python scripts/budget.py log pilot.db event.json
python scripts/budget.py summary pilot.db
```

首三秒弱但完播强时先换封面与开场动作。首三秒强而中途流失时标出流失秒对应的解释性对白。完播高、追更弱时检查尾声是否只剩一张字幕卡。排序时同时看样本规模、受众结构及来源差异，不用一次结果宣布题材成败。
