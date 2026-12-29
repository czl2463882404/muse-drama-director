# V4.3 动作戏提示词补丁

用现有 Muse Video 2 和 Muse Image 2。以真人电影特技表演为默认，动作设计服从剧情。此入口只写文本、校验分拍和制作离线预览。无需额外模型，也不提交视频任务。

此页为已有六阶段工程的兼容入口。新拍交锋采用 [V4.4 导演方法](directing44.md)，不要求固定分段。

## 工作顺序

1. 从原片标出每次交锋的发起者、目标、来向、演员自身左右、身体支撑点、道具持有手和动作结束状态。分开记录挥空和接触。先复核镜头里能看见的事实，再写欧美演员的调度。没有接触的威胁、躲避、反应镜头或群戏空镜使用普通 V4.3 分镜。
2. 先描述起幅。两位演员须能辨认，接触平面、落点、背景地标不被遮住。立刻要抓的东西仍在原持有者手里。首帧不预演命中、道具碎裂或倒地。重要配角在反打或续拍中复用同一张已确认定妆图。
3. 单次请求优先只解决一处难点。双方同框呈现来向、接触、反应和离开。真实时间连续表演，快速进攻时尽量锁定机位。侧跟只用一种方向。需要手、脚、脸或落点的特写时另拍插镜，保留原有接触主镜作为连续性证据。小景别只服务已有明确空间的动作。
4. 衣料受压、鞋底滑动、重心转移与道具脱手分别写成能看到的变化。让对方在触碰后产生反应，禁止对方提前后退。没有打中的动作只给衣物和空气声。落点写清材料和余震，台词、呼吸、背景声与后期拟音分开。
5. 群战先给全景，按动作顺序轮换两位前景演员。用衣着和地标区分，等候者只做可辨认的旁观或让路动作。倒地者保持原位，后续同机位不能清空。角色起身、靠近或换边必须交代过程。
6. 普通长对白沿用原 30 秒预算。此工具专用于高风险单次交锋，按 4–7 秒组织独立素材。没有必要把 4 秒全部用进成片。保留动作前后的剪辑余量，按实片挑镜。复杂动作分在两个独立请求时，下一拍继承上一拍的实际落点、姿势和物件状态，再决定能否继续。短棍离手和下一轮交锋应分拍。
7. 复核时优先看接触前后 3–5 帧，核对谁在主动、谁在被动、动作是落空还是受力、声音是否对应画面。结合 [接触与后果](action41.md) 和 [摄影实测](camera43.md)。文本检查不会判断实际命中、表演真假、手部结构或模型是否遵守时码。

## 可运行示例

在技能根目录执行。先读 [双人触靶示例](../assets/v43/fight.json)，复制到本剧目录后按素材重写。命令由助手执行。

```powershell
python -X utf8 scripts/fight43.py build assets/v43/fight.json --out fight-demo
python -X utf8 scripts/fight43.py audit fight-demo/prompts/Mitt.muse.txt
```

- 输入的 assets 沿用原角色与场景格式，路径相对输入文件。left 和 right 是起幅画面位置。actor 为接触发起者，target 为另一演员或已声明道具。extras 只收道具和背景人物。part 写入 force 阶段，side 明确持有侧、接触面或演员自身左右。
- timing 为六个拍内起点秒数。依次对应 prepare、touch、force、reaction、release、settle，含零点，严格递增，按 24 fps 检查相邻阶段是否占用不同帧。受力到反应大于 0.45 秒要求重排。长蓄势、画外受力、刻意延迟的剧情改用常规事件表并保留依据。每拍的 cue 绑定一个阶段，sound 写其声响。多声源逐个注明对应事件。
- from 填紧前一拍 ID，state_in 必须与其 state_out 一致，起幅站位保持一致。换人、改变机位侧别或可见换边时用 reset 和具体的衔接依据。静态姿态用 still，shot 仅写这一拍要达成的画面目的。support 描述支点。机位用 camera 指定 fixed、track_left 或 track_right，默认固定。目标反应必须可见。
- checked=true 仅表示导演复核了这份设计，basis 说明依据。未核时只输出 episode.json、fight.json、rehearsal.json。未复核或存在计划冲突时不生成开拍指令。ready 仅表示分拍可编译，仍要检查 missing 和 direct_missing。
- prompts 下 image.*.muse.txt 是首帧提示，片段名.muse.txt 是首帧驱动视频提示，附件顺序见 stills.json 和 manifest.json。首帧尚未生成时不能拿这份请求跳过首帧。direct 文件夹提供另一路仅用定妆和场景图的请求。两种模式的附件编号可能不同。相同 ID 的请求只选一条。旧计划的事件、台词和锁定信息不得被这个独立排练工具覆盖。
- audit 可以传多个已有提示词文件，返回可能缺失的时间、接触、受力结果、支撑点和同一镜头中的冲突。规则只按关键词提示，否定、比喻和多镜头段落可能误报或漏报。rehearsal.json 的 writing-guide 为本地写法示例，没有实拍验证标记。camera_examples 不会把例子自动塞进视频正文。

## 调研出处

以下链接仅为方法参考。仅使用原创中文规则、英文例句及已有本地案例索引，无第三方提示词或源码复制。

- [irenerachel/fight-prompt-director](https://github.com/irenerachel/fight-prompt-director/blob/main/SKILL.md) 提供角色行为差异与交锋因果的组织方法。采用其中的因果思路，按当前演员和时间重写。
- [kangarooking/director-skills](https://github.com/kangarooking/director-skills/blob/main/action-fight-prompt/SKILL.md) 适合对照分段、声响与动作结果。不能假定其他模型的时长和引用语法适用于 Muse。
- [LearnPrompt/awesome-seedance](https://github.com/LearnPrompt/awesome-seedance/blob/main/docs/templates/en/combat-choreography.md) 可查对接触平面和动作可读性。对快速接触未采用环绕拍法。
- 以上三库根目录标记 MIT，外部案例另查原作者权利。[RICKY556677/ai-film-skills](https://github.com/RICKY556677/ai-film-skills/blob/main/skills/write-fight-scene-prompts/SKILL.md) 可阅读多人调度的组织方式，本次未见根目录许可，未引入内容。
- [Muse Video 2 指南](https://dev.meta.ai/docs/skills/muse-video-2-guide.md) 用于复核媒体引用方式。生成能力以现有 Muse 驱动及实片检验为准。
