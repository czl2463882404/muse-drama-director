# V4.0 安装、升级与回滚

已安装的 Windows 环境直接使用。此目录包含完整导演技能、案例库、旧工程编译器、参考手册、命令行、V4 模板和离线测试。主生成驱动继续使用现有 muse-media，本包不携带账号、代理、Cookie、任务记录、模型权重或运行时。兼容原多 Profile、已生成素材复用、任务恢复和按集授权。保留旧的非海外及原创路径。

## 新旧版本

| 环节 | V3.5 已有 | V4.0 增量 |
|---|---|---|
| 拆镜与本地化 | 原片取证，剧情对照，英语改编和回译 | VIDEO.md 精确时间、哈希匹配、首中尾帧与视觉复核回读 |
| 拍前 | 角色锚点、衣橱、道具部件、首帧和末帧 | 逐拍双手、约束、持有、障碍、状态依据、动作阶段与信息先后检查 |
| 生成 | 4–30 秒编译、案例匹配、旧稿复用 | 按复杂度分段，保护动作，独立新拍可重排。稳定长对白优先用满 30 秒 |
| 表演和声音 | acting、声样、呼吸停顿、事件保护 | 14 个表演观察维度、听者反应、独立声音表、混音与分轨匹配、按帧试听 |
| 验收 | take34 审核、绑定、精剪 | 全片节奏检测、可选人脸和光流、原片成片分段同步、逐镜确认和换版失效 |
| 修复 | 补拍、改切点 | 单镜运动补偿、帧替换、外部蒙版合成、上下游复测和前后对照 |

## 安装

1. Python 3.11、FFmpeg 与 ffprobe 可从 PATH 调用。实测 Python 3.11.9、NumPy 2.4.6、opencv-python 5.0.0、pytest 9.1.1、FFmpeg 9.0.1。其他组合未逐一验证。已有兼容 OpenCV 时避免同环境混装多个 wheel。新环境解压后可在独立虚拟环境运行 `python -m pip install -r requirements-v4.txt`。FFmpeg 需有 libx264、minterpolate、loudnorm、maskedmerge 等。本机已具备，无需重装。
2. 完整 ZIP 解压可独立执行离线分析。接入已有驱动时，保持唯一的 `muse-media/skills/muse-drama-director/SKILL.md`。手工安装先将旧导演目录整体移到技能搜索路径之外，再把 ZIP 的顶层目录放入 skills。不要在已有目录上混合覆盖。
3. 使用同交付文件夹的安装工具时，保留 ZIP 和同名 .zip.sha256，在该文件夹内运行下列命令。工具验证安装包、临时解压、试编译，移出旧目录再切换。备份保存在解析后的主驱动根目录同级 director-backups。安装工具仅用于本交付内的可信包。

    python -X utf8 install40.py --media "../muse-media"

4. 在导演根目录运行下列离线检查。客户端若缓存了旧说明，重新加载技能或开启新会话后检查标题。生成服务连通、登录和额度不在离线验证范围。

    python -X utf8 -m pytest tests -q
    python -X utf8 scripts/director40.py plan assets/v40/watch.json --out checked.json
    python -X utf8 scripts/director.py plan assets/v35/episode.json --out board40

检查 checked.json 中 ready 和 submitted，后者应为 false。board40 内有电影分镜、提示词与 director40.json。真实素材就绪后沿用原 director.py 的 --check。转绘开拍仍要用户授权并同时使用 --submit 和 --greenlight。此次安装不提交任何生成任务。

## 回滚

在交付目录运行下列命令。也可移出整个 V4 子目录，把原目录从备份放回原位置，保留主驱动、原剧工程和任务记录。V3.5 只读取原有工程格式。V4 审阅表、报告和反馈文件另存。对同一任务不要重复提交。

    python -X utf8 install40.py --media "../muse-media" --zip muse-drama-director-v3.5-backup.zip

## 使用入口

先读 [V4 操作手册](production40.md)、[导演核对单](acting40.md) 和 [技术取舍](research40.md)。状态表中的未知、选区跟踪丢点、错误声线、口型、肢体结构、接触形变和剧情潜台词仍由视觉与听觉复核。未运行的大模型不计为实测。效果需按新剧调整。
