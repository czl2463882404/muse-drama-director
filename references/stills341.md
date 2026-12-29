# 电影首帧与图生视频 · V3.4.1

V4.4 自动起幅需明确 still 或绑定 frame。后续切点只在写了 still 时另建首帧，按 [新稿说明](directing44.md) 操作。

## 旧工程流程

1. 用 prepare.py extract 提取本集原片的镜头候选、关键帧和字幕。原片只作审读证据。先核对原始场次的目的、关键动作、反转和末拍，再做美国本土化与英语表演改写。
2. 编写新剧定妆、环境与道具。先确认脸型、服装、饰品左右、场景地标与光源方向。定妆可用单张肖像与二维转面图，不建三维模型。全剧统一画风，默认真人写实，尊重明确的其它画风。
3. 每段首拍和切镜拍先设计一张能停住的电影画面。使用 still 写动作刚开始时的构图，visible_refs 列出本镜需要的画面参考，必须来自片段 refs。给各角色固定画面左右位置、视线方向、前后景关系和焦点。不能提前画出下一拍的反转或碎裂结果。非切镜动作通常只写 shot。
4. 先看电影分镜.html 和逐场对照.html，核对出场人、动作时点和悬念。再读每段 .muse.txt，核对首帧、人物、场景和道具的附件顺序。默认只准备到待开拍，用户未授权时不实际生成。
5. 获得对应生成授权后，先出并复核定妆和环境道具，再出首帧，再按新目录重新编译查看实际图片。通过首帧复查后走图生视频。已有合格的实际末帧优先沿用，但切到另一机位时独立构图。按 [实拍复核与接片](continuity34.md) 检查表演、口型和手部，标出局部补拍点，按实际时间精剪。

## 配置与兼容性

prepare.py finish 默认给新转绘稿设置 production.storyboards 为 auto，未指定画风时选择 live。原先已编译的工程未设置此字段时保留原来的首帧与附件。希望在已保存的英文 A 或 B 线工程启用时，另存一份并显式写 auto。manual 只使用手工指定的帧。三维参考模式、视频编辑、续拍和动作视频沿用明确指定的路径。任何新建三维预演都需用户明确指定。默认流程不会运行 coverage34.py 或 previs.py。

```json
{
  "end": 4,
  "shot": "June catches the chair before it slides away.",
  "still": "June's left hand just touches the nick in the walnut rail. The indigo ribbon hangs below it.",
  "visible_refs": ["June", "Seat", "Hall"],
  "camera": "A tight insert on the hand and chair."
}
```

- 已有 frame 时优先保留。自动图命名为 Still_片段编号_拍号，保存到本剧 media 下的 stills 文件夹。英文指令从定妆、换装、布景和当前可见物件状态构建。图片请求不会读入原剧视频、对白、中文说明和其它作品素材。仅旧工程未填 still 时用 shot 推导起始姿态，仍须逐镜审读，尤其是道具变化拍。
- 不给听者镜头加画外人物。visible_refs 省略时默认用本段参考，剔除本拍画外发声人。角色在画外发声但手可见等特殊构图用手工 frame。当前版本图根据 focus 加入。visible_refs 不修改视频段既有的对白或声源。
- 10 个附件上限仍适用。若同段切镜密集，优先拆到自然停顿处或手工选关键帧，不自动删掉审批过的参考。修改画风、构图或演员后用 --baseline 对比同版 assets.json，避免继续用旧图。
- 运行 director.py image 只看单图请求，director.py video 查看对应段的真实英文请求。两者不加 --submit 均不提交。按集转绘实际提交仍需明确开拍并同时带 --submit 和 --greenlight。

## 独立试编

```powershell
python -X utf8 scripts/release.py assets/v341/episode.json --out ./试编
python -X utf8 scripts/director.py image assets/v341/episode.json Still_C01_01
python -X utf8 scripts/director.py video assets/v341/episode.json C01
```

[本版原创稿](../assets/v341/原创稿.md) 的开场先看手和椅背，反打妹妹，镜头不越轴。C03 末句只闻妹妹说话，镜头仍留在姐姐脸上。C05 使用姐姐换装后的参考图。每次实际制作重新创建设定与参考，禁止复制示例人物和画面。
