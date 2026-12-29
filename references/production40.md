# 漫剧导演 V4.0 操作手册

每集放一个工作目录。命令从技能根运行。JSON、SRT 用 UTF-8，配置中的相对路径按命令工作目录解析。所有输出使用新文件或新目录。视频用带单调时间戳的恒定帧率，优先 H.264 + AAC 的 MP4。帧号从 0 开始，区间含入点、不含出点。时间默认秒，原片与成片各自按实际帧率换算。可变帧率、损坏文件或非单调时间戳先另存恒帧率工作拷贝，核对音轨后重新拆镜，切勿复用原哈希。

## 原片

先按 [转绘手册](transfer32.md) 保留原始剧本、原话和人物对照。已有 rea-video 拆解时将其目录填在 rea，目录须含 VIDEO.md、video/timeline.md 和 video/shots 下逐镜文件。读取精确逐镜时间和工具推断，检查哈希、数量和覆盖。未装 rea-video 可省略 rea，改用本地亮度直方图和自适应差值候选。低对比反打、溶解和高速运镜容易漏切，原剧剪辑点仍须逐镜复看。

最小 project.json 只需两项，下面使用内置微型测试片自对照来检查安装。实际新剧换成不同片源。仅 extract 时可省略 film。

    {"source":"assets/v32/暗针-第01集.mp4","film":"assets/v32/暗针-第01集.mp4"}

    python -X utf8 scripts/director40.py extract assets/v40/project.json --out source40
    python -X utf8 scripts/director40.py report assets/v40/project.json --out check40

source.json 逐镜保留首、中、尾帧、自动推断、原字幕 original_srt、混音瞬态候选和 review。另存复核副本，填来源、证据与 [表演表](acting40.md)。没有足够证据的项保持空。report 配置加入 source_review 指向复核副本，哈希和边界一致才读取。也可用 reviews 按原镜头编号补充，后者优先。保留原始自动记录，不能将推断直接当作已审事实。抽样后必须回看快速动作、听者、字幕入出点和声音，缺证据时说明尚未看清的部分。

## 开拍前

在 V3.5 兼容分镜草稿上运行 draft。它生成单独的审阅表和原稿指纹，不写回原件。下例用包内已有完整排练表演示，可先直接运行。

    python -X utf8 scripts/director40.py draft assets/v35/episode.json --out pending40.json
    python -X utf8 scripts/director40.py plan assets/v40/watch.json --out directions40.json
    python -X utf8 scripts/director40.py compile assets/v40/watch.json --episode assets/v35/episode.json --out assets/v35/new40.json
    python -X utf8 scripts/director.py plan assets/v35/new40.json --out Ready40

新剧由助手填写 pending40.json，替换上面 plan 和 compile 的 watch.json。source 为 visual、human 或 script，basis 写证据，visual 还需 evidence 秒数数组。核实后逐拍设置 verified 为 true。不要批量通过。plan 产出 world、issues、segments 和从 0 开始的 pending 索引。ready 只表示这份表通过已实现的约束。compile 检查绑定、时长、镜头原文和指纹，另存同目录 JSON，英文表演进入 acting、声音进入 fx，再由原编译器检查。原提交、参考资产和已批准素材仍由原工具管理。换演员、换声线或换版分镜重新排练。

- beats 用全片起止秒，bind 按原片段 ID 和从 1 开始的拍号。每拍独立写 shot、acting、blocking、sound。后三项送模型的值使用可听、可见的英文，中文复核放 basis。原稿中的 line 是唯一对白正文。已有 voice 时不重复定义音色。
- kind 可选 dialogue、reverse、move、contact、fight。省略时按动作词初筛，显式优先。上限依次为 30、12、12、8、7 秒。普通运动通常 5–12 秒，稳定对白通常 10–30 秒。相邻同 unit 或上一拍 hold 为 true 时禁止切开。reverse、new_scene 开新段。冲突时修改动作设计。单组超推荐长度待复核，超过 30 秒阻断。自动规划以请求数、短于 4 秒的余量和前段利用率依次排序。handle 是需另拍的尾部余量，不得靠复制画面填补。
- 默认 reflow 为 false，仍按旧稿出请求，另给分段单。确认分段后，对无既有绑定的独立新拍可设 true 自动重组，每段重新编号。设置 continue_action 时按同场同装动作接片。已绑定实帧、沿用剪辑编号或一对一改编工程跟随分段单调整 draft 后运行原 prepare.py finish，再重新生成审阅表。禁止改写旧任务 ID、悄悄拆开旧请求或继续使用失效的审批。
- 仍保留 [首帧](stills341.md)、[接片](production35.md) 与 [案例库](casebook33.md)。旧工程的 director.py plan 导出增加 director40.json，含原片段内的分段建议和逐项检查。该文件是附表，和 draft 生成的表用途不同。

## 状态与动作

initial 是以人物、道具、场景 ID 为键的对象。逐拍 enter 与 exit 只写变化，缺省、问号和 null 都继承已知状态。明确放下时清空 holder，写 location、last_seen 和释放依据。causes 用“对象.字段”按项说明改变原因。jump 需 basis，时间省略仍要交代持物和伤情。防止把同场遮挡误写成时间跳跃。axis 换侧给 axis_basis。示例可直接作为 plan 输入。

    {
      "initial":{"A":{"zone":"hall","left":"empty"},"D":{"open":false}},
      "beats":[
        {"start":0,"end":4,"source":"script","verified":true,"basis":"门闩可见",
         "shot":"A opens the door.","exit":{"D":{"open":true}},"causes":{"D.open":"左手拉门"}},
        {"start":4,"end":9,"source":"script","verified":true,"basis":"两脚越槛",
         "shot":"A steps inside.","barrier":"D","exit":{"A":{"zone":"room"}},
         "causes":{"A.zone":"全景越槛"},"events":[{"actor":"A","once":"entry-1"}]}
      ]
    }

同一补丁不表示时间顺序，先在独立状态记录开门，再跨越。barrier 声明要经过的障碍。双腕 constraint 持续有效，wrist_span 和事件 span 同单位，free 表示该动作需要双腕自由。道具 holder、hand 与人体 left、right 同步更新。多次合法入场使用不同的事件 ID。事件 once 重复、requires 早于 reveals、超出 reach 的 distance、接触阶段缺失、标注受力与响应相反会被提审。contact 的 phases 依次为 prepare、touch、force、release、settle。比较 force 和 response 需同一空间坐标。自由飞行可写 airborne、gravity、acceleration、other_force。二维画面、器械反作用和镜头运动下，向量只能作为复核提示。系统不从单张图恢复三维动力学。

## 成片验收

    python -X utf8 scripts/director40.py scan film.mp4 --out measured.json
    python -X utf8 scripts/director40.py report project.json --out review40
    python -X utf8 scripts/director40.py review review40.json --folder review40 --out verdict.json

scan 逐帧读取成片。缓存可分别填 source_cache 和 cache，必须来自本人这次 scan，核对视频哈希并重算候选。成片报告默认复制两条视频和对照样片，保留目录结构即可离线浏览。report.json 和 sound.json 保留机器记录。双击 index.html，在问题、逐镜和成片切点中分别确认可用或驳回修改。状态与声音供核对。导出审片记录后运行 review，未决、驳回或换版均不能交付。浏览器本地存储可能不可用，必须保留导出文件。仅以画面差值提示技术问题，跨演员还原核对意图、动作、信息和情绪。

| project.json 的可选项 | 内容 |
|---|---|
| map | 原片、成片秒数对组成的二维数组，从 [0,0] 到两个视频末尾，双向严格递增。选取首次接触、听者反应、对白起始等共同事件。未填仅为比例预览。重排镜头分场处理 |
| observations、initial | 成片实测事件数组和起始状态。按时间顺序填写 start、end、original、action、emotion、source、evidence 及状态变化，语义事件由视觉复核提供 |
| story | 各项含 name、start、end 和实际发生秒 actual。缺失填 null，可设 not_before、not_after 限制揭示时机。原片最后的未解问题另列一项 |
| notes | 数组项含 code、start、end、note、fix、severity、confidence、evidence 秒数数组和 source，来源取视觉复核、人工复核、听辨复核或制作记录 |
| srt、back、vo | 英文 SRT 路径、字幕单行英文全文到中文回译的映射、画外音序号数组（从 1 开始）。烧录字幕仍需视觉复核 |
| colors | 每项 id、time、box。同一 ID 按时间记录，坐标为左上和右下的归一化四元组。主色相变化超过 35° 时核对光照、持有者与形状 |
| tracks | 每项 id、start、end、box，可设归一化位移阈值 jump。稀疏光流遇切点或少于 3 点停止，不跨遮挡自动重识别 |
| faces | yunet 与 sface 本机 ONNX 路径、references 角色到定妆图片或清楚正脸秒数的映射、samples 数组。每条 time、lead、max_faces。按最大脸比对，侧脸或前后景互换会误报。无模型时整项省略 |
| production、fixes | 前者为完整 plan 输入。后者为对照视频数组，每条 path、title、start 和 caption，标题说明左右版本 |

## 声音与局部修复

cues 是独立音频事件数组，每项用 track、name、start 标明用途与原铺轨秒数。可用 dialogue、vo、breath、room、footstep、cloth、metal、glass、door、impact、drop、siren、accent、music、pause、other。停顿加 end 和 max_db。动作声填 frame、独立干声 file 和截取秒数 trim。可在配置顶层加整条拟音分轨 fx_stem。优先按相关性定位分轨，再复查混音。无分轨时只在混音找候选。起音采用截取波形首次超过绝对峰值 18% 的时刻。delta_ms 正数表示晚，默认超过两帧提审。它可能把对白、原生声或提前铺垫当成撞击，需分轨复听。试听工具只重排提供干声且绑定动作帧的事件，16 kHz 单声道，db 默认 −18 dB，供定位，正式混音回原工程执行。

    python -X utf8 scripts/foley40.py project.json --out audition
    python -X utf8 scripts/motion40.py take.mp4 0 84 148 --out slow
    python -X utf8 scripts/director40.py repair patch.json --out repaired

优先顺序为重选切点、换反应镜头、改字幕与声音、恢复实速或单镜补帧、遮罩合成、短镜补拍、整段重排。先用 cut34.py 保护对白和关键动作。motion40 输入单镜的起止帧和目标总帧数，输出静音复制与运动补偿两版。patch.json 指定 film、replacement、in、out，可选 skip、cuts、protected、side 和 mask。skip 为替换源跳过的帧数，cuts 是切点帧号数组，protected 为保护区间数组，side 指分屏的 left 或 right，mask 为与整片同帧率同长度的灰度视频，白色替换、黑色保留。合成会重编码。工具不生成缺失背景。输出 after.mp4、compare.mp4 和 recheck.json，检查上下游切点、原声、重复与冻结。再对新片重新标帧、重新 report、复核和导出。任何技术指标都不能单独批准交片。
