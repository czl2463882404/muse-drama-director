# V4 技术选择与许可证核对

核对日期 2026-12-27 至 28。以下说明对应当次读取的源文件、README 与许可证。代码、预训练权重、训练素材及发行二进制分别核对。安装包保留既有案例库的 UPSTREAM-LICENSE.txt。未打入外部模型、FFmpeg、第三方项目源码或业务视频。项目自带的旧版微型回归素材保留。

## 本机实际运行

| 项目 | 核对位置及许可 | 决策 |
|---|---|---|
| [rea-video](https://github.com/JuneYaooo/rea-video) | 本地 src 提交 ebe853e，Apache-2.0。读 shots.py、videomd.py、review.py、performance.py、audio.py 和 docs/videomd.md | 读取 VIDEO.md、video/timeline.md 和逐镜精确时间，核对原片哈希。保留 made~ 推断与审片意见两路。两集复用已有拆镜，未改它的本地定制文件 |
| [FFmpeg](https://github.com/FFmpeg/FFmpeg/blob/master/LICENSE.md) | 主体 LGPL-2.1-or-later，具体构建可能为 GPL。本机通过命令行运行，libx264 构建不随包分发。读 vf_minterpolate.c、vf_freezedetect.c 和 [滤镜手册](https://ffmpeg.org/ffmpeg-filters.html) | 解码、时间戳、运动补偿、精剪、蒙版、响度与峰值。另用 OpenCV 识别运动中的周期重复，区分定格 |
| [OpenCV](https://opencv.org/license/) | 4.5 起核心 Apache-2.0，Python wheel 另含依赖。NumPy 为 BSD-3-Clause | CPU 直方图、帧差、HSV 选区、双向 LK 跟踪、相关性。按单镜工作，不下载模型 |
| [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) 与 [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) | 目录 LICENSE 分别为 MIT、Apache-2.0，核对 yunet.py 和 sface.py。[SFace 模型文件](https://huggingface.co/opencv/face_recognition_sface/blob/main/face_recognition_sface_2021dec.onnx) | 已实跑本机 YuNet 2023mar 和 SFace 2021dec，后者约 39 MB。只对同一改编版演员做抽样比对。参考图多脸时取最大脸，需复看。代码许可不能替代模型来源和具体用途审核 |

## 研究后未装入默认流程

| 项目与实际阅读文件 | 许可与取舍 |
|---|---|
| [SAM 2](https://github.com/facebookresearch/sam2) sam2_video_predictor.py | Apache-2.0，README 说明检查点同许可。传播前给关键帧正负点，遮挡处重新提示，切镜停止。仅支持从外部导入已备蒙版，4 GB 环境未跑 SAM |
| [CoTracker3](https://github.com/facebookresearch/co-tracker/blob/main/LICENSE.md) cotracker/predictor.py | 主体 CC BY-NC 4.0，部分组件另有许可。借鉴可见性和分块思路，商业默认链使用本地光流 |
| [VACE](https://github.com/ali-vilab/VACE) LICENSE.txt、UserGuide.md、vace_wan_inference.py | 代码 Apache-2.0，模型继承各基础模型许可。借鉴源视频、掩膜、参考图、姿态和深度分开约束。未装 Wan 或 LTX，实际修复使用已有替代源 |
| [RIFE](https://github.com/hzwer/ECCV2022-RIFE) inference_video.py 与 [rife-ncnn-vulkan](https://github.com/nihui/rife-ncnn-vulkan) src/main.cpp | 两仓代码 MIT。切点保护、时间步与 Windows Vulkan 路径有参考价值，模型权重、依赖和驱动另核。未实测其速度或伪影，两集样例只用 FFmpeg |
| [ProPainter](https://github.com/sczhou/ProPainter/blob/main/LICENSE) inference_propainter.py | NTU S-Lab 1.0 非商业。只借鉴邻域上下文复核，未执行移除、背景补全或分发 |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) content_detector.py | BSD-3-Clause。参考色彩变化和最短时长，优先复用现有拆片，不另加依赖 |
| [MediaPipe](https://github.com/google-ai-edge/mediapipe) hand_landmarker.py | 框架 Apache-2.0。手部关键点、左右手和时间戳只能辅助核对，投影重叠不证明握住。未下任务权重 |
| [SyncNet](https://github.com/joonson/syncnet_python) LICENSE.md、SyncNetInstance.py | 代码 MIT，预训练文件与检测器分核。了解口型偏移和置信度计算。未运行，混音相关性不作口型评分 |
| [MMAudio](https://github.com/hkchengrex/MMAudio#license) demo.py | 代码 MIT，仓库说明检查点 CC BY-NC 4.0。保留原生产声能力和本地干声库，不将权重打包 |
| [F5-TTS](https://github.com/SWivid/F5-TTS) src/f5_tts/api.py | 代码 MIT，[官方模型卡](https://huggingface.co/SWivid/F5-TTS) 标明 CC BY-NC 4.0。情绪节奏通过原 Muse 声线、表演与停顿安排控制 |
| [VBench](https://github.com/Vchitect/VBench) vbench/subject_consistency.py | 代码 Apache-2.0，依赖另核。参考起始帧和相邻帧双重比较，未运行完整基准 |
| [IntPhys2](https://github.com/facebookresearch/IntPhys2) IntPhys2_transformers.py、LICENSE.md | CC BY-NC 4.0，另限评估目的。仅参考遮挡后再出现的成对反例思路，未使用数据集或模型 |

## 论文与评估边界

[PhyGenBench](https://arxiv.org/abs/2410.05363) 启发按物理事件定位问题，设计接触、消失和受力检查。[接触保持与动作重定向](https://arxiv.org/abs/2109.07431) 提醒换演员时同时看接触和穿插。[MovieAgent](https://arxiv.org/abs/2503.07314) 的分层组织用于区分场次、镜头与动作。调研时还查看了 [Hugging Face 视频基准索引](https://huggingface.co/Video-Bench/Video-Bench)。没有运行这些论文的实验，也没有把抽样结果折算为物理准确率。

4 GB 显存默认顺序为 CPU 扫描、可选本地 ONNX 与选区跟踪、必要时另选外部高成本生成或修补。未配置外部模型就明确保留待审。商业制作默认排除带 NC 限制的代码或权重。生产环境不自动联网、不注册、不传片、不购买服务。
