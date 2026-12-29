# V4.1 接触、反应与后果

仍使用 scripts/director40.py。V4.0 的原片拆镜、英文剧本、案例库、定妆首帧、末帧继承、分镜发布和 Super Muse 多 Profile 驱动保留。原版 director.py plan 给每拍增加 attention 提醒，旧版提示词不重写。新稿默认使用 4.1 的独立审阅表。分析完全离线，未授权生成时只出待拍方案。

## 一次动作要让观众看懂

先找下游的结果。手表滑到谁面前，谁接住掉下的瓷杯，谁在下一场护着右手。倒查前镜能不能用画面解释。若原片有明确的物件或指部特写，改编也应有同等证据。不得把两人靠近、掌心相碰、同框或声音峰值当作已经表现了关键动作。

1. 确定动作双方、接触点、左右侧、承重或阻力、被动方反应和结果。先设计一个能连续完成的主动作，再为遮挡点安排局部插镜，保持屏幕方向、衣袖、指位、前景结构和上下游视线。普通接触也可使用轻微阻力，例如物件滑动后减速。激烈表演依靠错位、表情、镜头和声音，不实际伤害演员。
2. 一次动作可跨镜头，剪辑控制在最短完整区间。发力前必须有准备和接触，反应要跟随刺激，释放后补结果。对抗动作可先拍手部局部，再切反应，最后回到同侧构图。若生成器反复把冲突做成握手，单拍关键部位、明确被动方的反向运动，删掉重复抓握。独立生成不足 4 秒的插镜留前后余量，精剪时只取需要的帧。不靠长时间慢放表现受力。
3. 对齐字幕、重音和动作。标出实际触碰、发力、呼吸或惊叫、退开和落稳的画面帧。听清原生声，缺层再铺拟音，不用同一音效盖住两个不同动作。后续结果可晚于释放数场，需明确关联。若只是人物夸张或转述，标明画外依据，切勿补造没有发生的动作。

## 拍前命令

以下命令在技能目录使用新文件名运行。附带 [手表交接排练](../assets/v41/plan.json)，可独立验证，示例人物和画面不混进新剧。

    python -X utf8 scripts/director40.py draft assets/v35/episode.json --out pending41.json
    python -X utf8 scripts/director40.py plan assets/v41/plan.json --out check41.json
    python -X utf8 scripts/director40.py compile assets/v41/plan.json --episode assets/v35/episode.json --out assets/v35/staged41.json
    python -X utf8 scripts/director.py plan assets/v35/staged41.json --out Ready41

仅在主动选择 V4.1 逐拍复核时用 draft 生成自己的 pending41.json，助手按拍填写。表中的原文、对白、拍号以及原稿哈希必须与剧本一致。表演、动作、声音要求写英文，复核说明可写中文。compile 将六步动作描述写入对应拍的 acting，并交给原编译器。V4.1 版表中 kind 为 contact、fight 或被关键词识别到接触的拍，必须填写事件。确有误判或上一拍已包括完整的同一动作时，用 contact_exemption 写明原因。程序不会猜测所有自然语言用法，漏识别时由导演显式补 kind 和事件。旧的极简事件需补证据后再用新审阅表编译，既有正式工程仍可走旧入口。

## 事件格式

每个 events 项有唯一 id，contact 为 true，actor 为主动方，target 为受作用的人物或物体，part 为部位，side 区分左右或物件相对方向，result 是可观察结果。followup 为 true 时，后续镜头必须填写 consequences。示例中的 result 只说观众能见到的动作。原状态机 phases 保留五项，beats 强制独立表达六步，包含 reaction。

    {
      "id":"catch01","contact":true,"actor":"A","target":"B","part":"wrist","side":"right",
      "result":"stopped","followup":true,
      "phases":["prepare","touch","force","release","settle"],
      "beats":{
        "prepare":"B starts to reach for the departing elevator",
        "touch":"A catches the cuff of the reaching sleeve",
        "force":"The right wrist stops as the sleeve pulls taut",
        "reaction":"B looks back in surprise",
        "release":"A lets the cuff fall",
        "settle":"B steps away from the closing door"
      }
    }

后镜记录同一对象及部位。若原片承诺了单指动作，part 使用 finger，具体是哪根手指写入 beats.force 和复核说明，按演员自身区分左右。用 wrist 代替 finger、改变角色或提前出现结果都会触发复核。内置中英文词表只覆盖部分手指、手腕、肩膀和脚踝表达，其他对象可以用稳定 ID 显式关联。

    {"consequences":[{"from":"catch01","target":"B","part":"wrist","side":"right","result":"stopped","frame":212}]}

## 拍后证据

沿用 [V4 操作手册](production40.md) 的 project.json、report 和 review。observations 里的事件应来自重新观看成片，保留实际秒数区间，允许将一个跨切点动作登记为同一个观察区间。给上面的事件增加下列字段，后果 frame 也用成片帧号。真实素材替换后重新标帧。帧号从 0 开始，入点含、出点不含。

    {
      "frames":{"prepare":121,"touch":132,"force":138,"reaction":144,"release":157,"settle":166},
      "source":"visual","basis":"袖口先收紧，对方停步后转头，随后松开。",
      "visible_part":"wrist","visible_side":"right"
    }

六帧应各不相同、顺序正确、位于当前观察区间。受力到反应默认超过约 0.45 秒提审，可配置 reaction_limit 帧数。需要迟疑、慢镜或蓄势时用 delay_reason 解释。反应本就与触碰同时或滞后时，以真实帧为准，保留疑点并人工处理，不能为通过编造帧号。

打开 index.html 的“动作与状态”，对照前景、六帧和结果。report.json 含 contacts、measurements 和 evidence_hashes。视频、报告或关键证据图变化会使旧审阅失效。对动作依据、手部模型、选区测量的疑点，点确认必须写依据。驳回后按最小失败范围返工并复查上下游。高置信视觉判断仍不是自动签收。

## 遮挡、参考和背景

- 障碍物在同一区域内也会穿过脸。带 barrier 的拍和被判为有隔挡的拍填写 occlusion。fixed 为不能穿过的部位，allowed 为允许通过的部位，crossed 为实际观察到的通过项。后两者可为空数组。reference 说明遮挡顺序和观察角度。拍后 verified_frames 至少三个不同帧，覆盖靠近、关键遮挡和退回。按机位调整，栏内反打不强求画面中有栏杆。
- 登记 reference_review 列表，每项用 file、sha256、approved 和 basis 记录已核的本地参考。复用定妆只取脸和衣着，结构错位的合照不得用于起始构图。程序核对登记的文件和通过记录，不能从文字推断参考图的遮挡正确性。
- background 按可见地标记录人物 ID 数组。例如同一个沙发前一镜有两人倒地，下一镜为空且没有移动交代，必须复核。背景未入画就不填，明确无人填空数组。变化用 background_basis 按地点说明原因。内心独白用 voice_mode 为 internal 和 speaking_mouth 为 false，先看成片再记录。

    {"barrier":"rail","occlusion":{"fixed":["head","torso"],"allowed":["right_forearm"],"crossed":["right_forearm"],"reference":"前景立柱压在脸前，手臂从较低空隙伸出","verified_frames":[110,135,161]}}

## 可选本地检查

在 report 的配置顶层指定以下区间。每段单独测，避免跨机位追踪。没有对应结构就省略。参数为示例，必须在本剧实片上重新取值。

    {
      "rails":[{"id":"door-post","first":22,"end":58,"x":160,"half_width":12,
        "anchor":[20,86],"inspect":[160,486],"search":12,"min_gap":42}],
      "hands":[{"id":"transfer","first":115,"end":149,"model":"models/hand_landmarker.task","expected":2}]
    }

rails 适用于接近竖直的前景硬边。x 是首帧中心横坐标，宽度和范围单位为解码像素。anchor 是对比清楚的定位纵区间，inspect 为不应断裂的纵区间，均为左闭右开。默认深色杆，浅色设 light 为 true。OpenCV 在局部搜索双边并检查直线，再与锚点颜色比较。contrast、tolerance、max_green、max_red_blue 可调整。丢点单列，不当作无异常。反光、镜头平移、半透明材料、合法遮挡和投影都可能误触发。更复杂的前景仍需人工跟踪或外部蒙版。

hands 采用本地 MediaPipe Hand Landmarker，expected 指画幅内理应可见的手数，可用归一化 box 限定区域。模型须单独提供。未安装会显示未运行。本机复核用独立目录加载 MediaPipe 1.5.0 与 float16 任务文件，技能包不打入依赖或权重。手数与预期不同仅表示值得检查，局部特写常看不全掌根，不能据此断定缺指或接触真实。两种候选的 min_frames 默认 2，统计整个指定区间中的触发数，不保证连续。

## 部署与回滚

安装命令从交付文件夹执行，保留 ZIP 及其 .sha256 文件。Python、OpenCV、NumPy、FFmpeg 与 ffprobe 沿用 [原有依赖](upgrade40.md)。安装工具仅切换导演子目录，保留旧目录，主生成驱动不变。本机已原位更新，不必重复安装。

    python -X utf8 install41.py --media "../muse-media"
    python -X utf8 install41.py --media "../muse-media" --zip muse-drama-director-v4.0-backup.zip

检查版本时看 SKILL.md、agents/openai.yaml。技能根目录运行 python -X utf8 -m pytest tests -q。脚本文件名保持 director40.py，避免破坏历史工程的调用。
