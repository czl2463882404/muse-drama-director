# V3.4 欧美转绘与连续性

以原剧证据为准。一次处理一集，剧本和素材按剧隔离。默认不提交、不调用付费服务。以下命令在技能根目录执行，所有新输出使用空闲名称。需要 Python 3.11、FFmpeg 和 FFprobe，三维渲染另需 NumPy、Numba。独立离线包没有账号与媒体驱动。

## 逐镜核对

视频从 [转绘手册](transfer32.md) 的 extract 开始。读片后由助手填写本剧 decisions.json、bible.json、draft.json，再执行 finish。打开分镜页的逐镜检视。shot-map.json 列出每个原片切点区间、其中的事件、相交字幕、对应英文拍和每场两版时长。原镜头可以对应多拍，反打与画外音要分别看发声人和出镜人。跨场的长镜会在不同场各计一次。空白候选要看静音反应、空镜、片头或遗漏。时码相交只说明关联，动机、对白含义、亲属关系和结局由导演确认。片源只有文字时不编造镜头统计。

[《门边的座位》中文稿](../assets/v341/原创稿.md) 演示五场戏，完整的 [角色和道具](../assets/v341/bible.json)、[拍表](../assets/v341/episode.json) 与 [原剧事件](../assets/v341/original.json) 可查。示例仅看字段。新项目重新设计演员及所有参考。

```powershell
python -X utf8 scripts/release.py assets/v341/episode.json --out ./离线试编
python -X utf8 scripts/subtitle_check.py ./离线试编
python -X utf8 scripts/director.py video assets/v341/episode.json C03
```

## 物件与换装

- 每件易碎道具在 states 建一条状态，parts 列出稳定的英文编号及识别点。破碎前把相应区域记作连在一起，破碎后继续用同一组编号。各 variants 的 positions 必须完整。每一项要有 orientation。落地时写 place，持有时写 owner、hand 和 grip。hand 可选 left、right、both，左右以人物身体为准。动作文本用 text，静止时用 hold，已发生的动作不在下一镜重演。
- 每个版本用 ref 绑定相应物件参考图。位置或持物方式改变时不能复用同一张落稳图。changes 触发目标图自动入附件，在动作末尾提示对齐。不要再把其它状态图手填进 refs。模型可能提前展示变化，需要复核。单次附件超限先移除无关参考。
- 画面出现道具，写 track 和 focus。特写可用 `"show_parts":{"Locket":["Lid"]}`，只在本拍描述蓝点盖。底壳仍保留在状态记录中。原片未明确抓握侧时先复看，不捏造证据。
- casting 内用 outfits 增加服装编号、独立路径 path、衣服 wardrobe 和可选的 accessory。片段 refs 仍写原角色，另写 `"wardrobe":{"Nora":"NoraRain"}`。换装或恢复原衣需说明 wardrobe_change。图像请求继承原脸和体型，视频实际上传该版服装，原说话人和声线保持不变。以后每段都要指明仍在使用的变体。用 director.py plan 的 --baseline 对照上一版 assets.json。
- 真实素材未到位前只交付定妆、电影分镜和视频指令。示例的 C01 检查椅背缺口和蓝带，C05 检查珍珠项链、婚纱与外套叠穿。

## 可选三维预演，默认关闭

只有明确指定三维预演时才运行以下命令。普通转绘走 [电影首帧流程](stills341.md)，不依赖三维渲染库。

```powershell
python -X utf8 scripts/coverage34.py assets/v341/episode.json C01 June Kit --out ./机位 --video
python -X utf8 scripts/previs.py ./机位/scene.json --reference --out ./调整版.mp4
```

先全景，后续切镜按该镜唯一可见说话人切同轴越肩。多人或声源不清保留双人景。cameras.json 记录镜号对应时间、视点、焦距和对白。scene.json 为可编辑轨道。左右入参指定初始站位，正 Z 为摄影机一侧。模板只供排演，不能准确复刻场景、手部和表情。需跟随真实走位时修改轨道，明确过轴理由。竖屏参考版 720×1280、横屏 1280×720，24 fps。不得将参考片称为模型实拍。省略 --video 只导出轨道。

## 实拍复核与接片

以下命令仅适用于已经取得本集实际视频的工程。下列命令用假设的同构图片段演示，样例剧本中不同机位不应直接接帧。假定工程根目录为当前目录，脚本路径按安装位置调整。素材保存在本剧 media/Seat 下。不要把中文原片、预演或其它剧视频当作拍摄结果。

```powershell
python -X utf8 scripts/take34.py audit episode.json C02 media/Seat/C02.mp4 --out 核查02
python -X utf8 scripts/take34.py verdict 核查02/audit.json C02-review.json --out 处理02.json
python -X utf8 scripts/take34.py bind episode.json C02 media/Seat/C02.mp4 核查02/audit.json C02-review.json --out 接入03.json
python -X utf8 scripts/director.py video 接入03.json C03
```

1. 审核页在 核查02/复核.html。按实际显示帧时间取每拍首尾、邻帧和中段。时间依据计划等比例分配。切镜错位时用 conform.py 校准实际时点，避免把抽样当成真实剪点。对照完整视频和音频检查七类问题，再导出 C02-review.json。涉及说话人却无音轨时判需修复。语义判断来自人工或逐项查看画面的视觉模型。
2. 自动检查的经验阈值为 8 位灰度均值低于 8 或高于 247、极差低于 12、相邻抽样平均绝对差高于 48。触发提醒须写复核备注。手动确认曝光和切镜是否有意。漏项、未知值、底稿变化、报告异常都不能得到通过结论。verdict 未通过返回退出码 2，列出对应拍与修复建议。修复后重新抽样。
3. bind 只对同一场景下相邻的新拍模式有效。先确认前后机位相同，无跳时换装。只允许接到尚未指定首帧或与上一段共用接点图的拍。提取最后一个真实解码帧，另存工程，保留原稿。重新编译时验证视频、接点图、上一段请求和附件摘要。换版后从未绑定的原稿重新开始。复核摘要用于版本关联，不是身份认证。
4. 对绑定后的下一段实拍再运行 audit，可加 `--regions 区域.json`。例如 `{"蓝点盖":[0.1,0.25,0.45,0.7],"袖口":[0.6,0.5,0.95,0.95]}`。坐标从左上至右下归一化。未指定时比较全画面。同构图下将末帧与首帧缩至相同采样网格，平均 RGB 绝对差超过 14 提醒复查。曝光、压缩、机位影响差值，低差值不证明持物者或脸型正确。

## 精剪

```json
[
  {"file":"C01.mp4","in":0,"out":96,"protect":[8,88],"reason":"保留质问和完整反应"},
  {"file":"C01.mp4","in":100,"out":190,"reason":"跳过重复起手"}
]
```

剪辑单文件路径以剪辑单所在目录为准。运行 `python -X utf8 scripts/cut34.py 剪辑单.json --out 片段.mp4`。仅处理同规格 SDR、24 fps 恒帧率素材。帧号从 0 起，左闭右开。按实际复看标 protect 保护对白和动作，必要时加 sha256 锁版本。同源区间重叠需写 replay 理由。生成同名 .edit.json，保留输入与输出帧范围。成片另行重排字幕、复核音画同步和响度。

