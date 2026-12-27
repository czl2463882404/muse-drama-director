# Super Muse 项目发行反馈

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
