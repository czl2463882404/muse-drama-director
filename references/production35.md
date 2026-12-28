# V3.5 开拍与复核

默认不建模。每部新剧独立建库，示例仅用于离线测试。未获开拍指令不提交。

## 英文提示词

在本剧 bible 或 assets 中为辨识度高的角色、场景、道具填英文 anchors。只写跨镜不变的可见特征，例如六角表壳、铰链下两道平行划痕。临时光线、人物持物手、镜头方向和破损状态另记。换装图也写保留的脸部特征。父图与子图共用的 anchors 不得包含要替换的造型。检查 draw 中的结构是否在 desc 或 anchors 中有依据。工具不会把产品图背景和角度全部带进剧情。

逐拍 acting 写角色在本镜可见的反应。让表演有具体触发点，听者可以先停手再移开视线。画外说话时只安排画面中听者的反应。对白仍只在 line 出现。hold_reason 记录需要保留的停顿，允许中文，不发给模型。

## 离线运行

在技能根目录运行以下命令，输出使用新目录。

    python -X utf8 scripts/director.py plan assets/v35/episode.json --out ./rehearsal35
    python -m pytest tests/test_compat35.py -q

打开 rehearsal35/电影分镜.html 展开排练单。逐拍时长减去估计发声和停顿即余量，达到两秒且无音效或留白说明时提示复核。按实际表演调整 end，不自动剪掉反应。沉默拍单独审查。

## 接片

- join 省略或 auto 保留现有首帧方案。按原片动作手工判断接点。
- 同场同装且同一动作直接延续，下一段填 join 为 action。上一段先按逐镜手册运行 take34.py 的审片与绑定流程。未完成前保留起始位，不制作重复首帧，阻止该段视频提交。手工独立首帧有冲突时先决定保留哪种构图。
- reverse 反打，jump 时间跳跃。两者保留独立首帧，禁止绑定上一段末帧。检查两侧视线、光源与空间。已有视频续拍仍按原 mode 执行。

## 声样和精剪

只从本剧已核准、已听辨的单人干净对白提取。以下文件名为用法示例，使用本剧 media 子目录。脚本需要 PATH 中的 FFmpeg。

    python scripts/voice35.py media/solo.mp4 media/Nora.wav --start 1.2 --seconds 11

复听后在 assets 登记角色为 voice 的音频素材，并在对应人物 speech.voice 填素材名。没有干净独白就保留无声样状态。带声样时不自动追加 tone，逐句 delivery 保留情绪，避免重复描述音色。文件存在仅表示附件已备。发音、音色和口型分别审听审看。

实片按 take34.py 抽样，逐拍核对可见特征和表演。按最终实拍时码单独写 events.json，沿用剪辑单文件名，24 fps、出点不含。每条对白、动作和关键音效写独立区间，按预期顺序排列。每个区间要由一行完整覆盖，避免在受保护区间内切镜。

    [{"file":"B.mp4","in":115,"out":124,"reason":"第一声"},{"file":"B.mp4","in":139,"out":149,"reason":"第二声"}]

    python scripts/cut34.py cuts.json --events events.json --out master.mp4

仅核对登记的源帧范围，未自动识别音效。省略 --events 兼容旧剪辑单。

## 依据与限制

[Meta 视频指南](https://dev.meta.ai/docs/skills/muse-video-2-guide.md) 建议声样约 10–12 秒并单独核对音色，提取工具采用这一范围。参考 [ViMax](https://github.com/HKUDS/ViMax) 的生成前分镜覆盖检查和 [Drama Skills](https://github.com/zenstory-ai/drama-skills) 的停顿与原声保留思路。复查本地 [Muse 案例库](https://github.com/xianyu110/awesome-muse-video-2-prompts) 争执场景评估记录，采用听者反应和动作安排，不沿用样片素材。
