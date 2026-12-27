# Super Muse 制作流程

以 Python 3.11 运行。下面的 `$S` 指向本技能文件夹，使用正在读取的 `SKILL.md` 的父目录。项目源目录与本机安装可以是同一份文件。优先在独立创作目录工作，新剧从空目录建立角色和场景。命令使用 PowerShell。

## 用已编译的本集工程预览

```powershell
$S = Join-Path $HOME ".agents/skills/muse-media/skills/muse-drama-director"
if (-not (Test-Path -LiteralPath "$S/SKILL.md")) {
    $S = Join-Path $env:CODEX_HOME "skills/muse-drama-director"
}
$D = Join-Path $S "scripts/director.py"
python -X utf8 -B $D plan ./episode.json --out ./分镜-v01
python -X utf8 -B $D video ./episode.json A01
```

`plan` 和未带 `--submit` 的预览只读规划和文件存在性，均不启动浏览器，不调用生成服务。

- `plan` 校验结构，列出缺少的素材和预计生成秒数。`--out` 创建新目录，包含可打开的 `分镜.html`、文字分镜、附件顺序、逐段视频正文、完整网页指令和 `manifest.json`。预演文件存在时，点网页上的分拍时间单独播放。网页通过相对路径读取素材，移动时保留目录关系。改计划后导出新版本。`--strict` 要求所有视频段引用的文件已存在，初稿缺后续段的上游视频时无需加它。
- `video` 预览指定片段，核对 `files`、`prompt`、`request`、`missing` 和 `warnings`。执行时按当前 JSON 重新编译。`image` 预览单个素材的出图要求。旧版中文工程沿用 Super Muse 的图像包装，英文工程使用下方的完整图像指令。
- 素材齐备后，单段或单图加 `--check` 调用本地校验，先看提示再决定是否需要调整。它会检查真实的附件顺序、媒体类型、驱动和文件限制，有 FFprobe 时也检查帧率、预演时长和音轨。不会启动浏览器或生成。相同检查也在提交前执行。
- 影片最终时长按剪辑点核算。`seconds` 仅统计此版计划中所有请求的秒数，不含重试、参考输入、备用条或剪掉部分的额外成本。

可选的跨集资产、招式、光照、站位、状态继承和旧版对照按 [整季制作与字段](series.md) 处理。

## 计划字段

用 UTF-8 JSON。国内短剧优先读 [转绘流程](transfer32.md)。根字段为 `title`、`ratio`（TikTok A、B 线默认 9:16，其余默认 16:9）、`look`（全片可见画风，可省）、`assets`（可省）、`clips`。硬性校验失败时先修 JSON。不要手写 `@Image1` 等编号。

**assets** 用人名或具体物件名作键。每项有 `role`、本地文件 `path`（相对 JSON 所在目录或绝对路径）、可选 `desc`。脚本不下载网址。文件和素材名按当前项目明确指定，引用外来计划先复核本地路径。

| role | 用法 |
|---|---|
| `character`、`place`、`prop`、`style` | 人物、场景、道具、风格。只给 `desc` 可作为纯文字设定，附图时只补充图中不易看清或必须保留的事实 |
| `face` | 面部表演参考。名称明确对应角色 |
| `frame` | 镜头首帧、中间姿势或目标尾帧，按镜头绑定，不放进 `refs` |
| `video` | 原视频、动作示范或三维预演。用 `source` 指定 |
| `voice`、`audio` | 分别用于角色声线与整条原声音轨。前者绑到台词，后者用于 `copy_audio` |

要用 Super Muse 生成的图片素材另写 `draw`，可选 `from` 参考图片名称数组与 `ratio`。先画无上游的定妆和环境，检查后再画依赖它们的关键帧。已有素材无需生成。角色名和素材名要和正文中的称呼一致。额外的对白节奏、情绪或道具状态写进对应的拍，不要藏在素材文件名里。

**clips** 依次列出生成片段。

| 字段 | 用法 |
|---|---|
| `id` | 互不重复的短编号，例如 `A01`。用于导出文件名 |
| `mode` / `source` | 默认 `new`，不设源视频。`continue`、`cut`、`edit`、`motion`、`previs` 选择一条视频资产作为源。续拍只用验收通过的真实片段 |
| `refs` | 本段用到的角色、表情、地点、道具和风格名数组。每段重新声明。脚本按真实文件去重并按类型编号 |
| `start` | 开场状态。`cut` 必填，直接写切到的对象和机位 |
| `beats` | 见下。最后一拍的 `end` 决定生成时长 |
| `end_frame` | 目标尾图素材名，最后一拍要交代怎样到达 |
| `sound` / `copy_audio` | 声场说明 / 唯一原轨来源，后者填 `audio` 名或 `source` 对应的有声视频名。原声复制不能用于续拍，也不要再加声线样本 |
| `goal` / `check` | 叙事意图、验收标准，仅用于分镜与复核 |

**beats** 每拍填 `end` 和 `shot`，从 0 累加，`end` 是片段内绝对结束秒数，可带小数，最后一个须为 4–30 的整数。`shot` 写画面与行为。`camera` 写景别、机位和摄影机启停，由 `previs` 驱动时只留在分镜供验收，避免与参考视频冲突。`cut: true` 表示在这个时间段开始处换镜；第一拍不填。`frame` 在首拍和换镜时是开场图，其他拍是该拍开始时的中间状态。`continue` 第一拍不另设首帧。

对白用 `speaker`、`line`。人名需列在 `refs` 并声明为角色。`delivery` 是说话方式，例“用普通话轻声”。`voice` 可选，指向声线资产，同段按人复用。`fx` 写本拍拟音。未说话的时段不填 `speaker`。原文台词只写在 `line` 一次。进场、转身、接触和落地的实际时点需回看生成结果。

画外独白或声源不入画时，在该拍写 `offscreen: true` 并照常填写 `speaker` 和 `line`。这样台词会进排练时间表，指令会明确画内人物闭口。当前拍还需要其他人开口时，分成相邻两拍。多角色同段但只有一个声样时，逐句复查实际说话人，必要时单独补录。不要把对白塞进拟音字段。

## 英文工程与生成指令

在单集或共享设定里写 `"locale":"en-US"`、`"en-GB"`、`"en-CA"` 或 `"en-AU"`。只需通用英文时写 `"language":"en"`。二者同时给出时要对应。省略二者仍走 V2 中文模板。未指定画幅的普通工程保留 16:9，TikTok 工程明确写 `"ratio":"9:16"`。

- `title`、`goal`、`check`、`post`、`zh` 和本地路径可以用中文。进入模型的角色名、画风、绘图要求、分镜动作、口音、对白、站位、灯光和状态描述等直接用英文编写。编译器会拦截中文字符和全角标点，英语是否自然还需要试读。
- `style_prompt` 是图像与视频共用的美术说明。使用 `production.style` 时由预设及 `production.direction` 生成该字段。`look` 另行保留，适合限制本集光色和构图。换画风后用 `--baseline` 复核资产。
- 一拍对白可以写成下面这样。口音优先使用 `accent`，未提供时先听 `voice` 声样，二者均无时按地区给出默认英语提示。`pause` 是句内预留的总停顿秒数。`wpm` 用于排练估时。具体断句和表演写在 `delivery`。

```json
{
  "end": 4,
  "shot": "Lena sets the scissors down and meets Blair’s eyes.",
  "speaker": "Lena",
  "line": "I said I'd read it.",
  "accent": "General American",
  "delivery": "quietly, stress the word read",
  "wpm": 135,
  "pause": 0.3,
  "zh": "我只说过我会看。"
}
```

英文模板按事件顺序描述段落，保留关键帧到达时点。精确剪点以分镜和剪辑为准。每条 `片段编号.muse.txt` 是完整视频请求。`manifest.json` 中的 `images` 通过 `request_file` 对应 `image.001.muse.txt` 等完整图片请求。`manifest.json` 本身含本地路径与导演备注，只交付所选请求正文和相应附件。

本地 `image_channel.py` 在独立进程内适配图片拼词，复用原驱动的账号选择、附件和提交逻辑，在上传前比对指令。接口不兼容时会报错。视频沿用 `directed`。离线预检和模拟传输只验证本机请求，网页是否改写及实际模型要等有生成授权后再查记录。

## 只有明确要求生成时执行

```powershell
python -X utf8 -B $D image ./episode.json 青禾 --submit
python -X utf8 -B $D image ./episode.json 悬桥 --submit
python -X utf8 -B $D image ./episode.json 桥头起跑 --submit
python -X utf8 -B $D video ./episode.json A01 --out ./成片/A01.mp4 --submit
```

以上按素材依赖分步运行。审核 A01 后再单独生成 A02。`--out` 对视频必填，图像输出由 `path` 决定。已有同名文件会停止，另开版本并更改后续引用。只在用户指定时传 `--profile`。工具自动找本仓库或已安装的 `muse-media`，找不到时用 `--muse` 指向其可信 `scripts/muse_media.py`。执行过程中让命令继续运行，等待同一会话结束，避免又开一条。异常时按原工具返回值定位，有拒答或额度不足停止该生成，保留分镜和已完成文件。

`directed` 是本地视频 CLI 的原文模式。它不套用单图首帧、无缝延续或末尾通道模板。请勿把它当成上游模型选项。若本机安装的旧 CLI 缺此支持，先交付分镜与可粘贴指令，使用同仓库的适配版本。`model_confirmed: false` 表示未获得可核实的模型标识，不证明失败或成功使用某版本。
