# 现成 PiPER 关节/位姿模型调研与评测

日期：2026-12-04  
目标：判断能否直接使用公开的预训练模型，从单目 RGB 视频中恢复 PiPER 的 6 个关节，
用于 PiPER Digital Twin 的数字孪生 Demo。

## 1. 结论先行

**没有找到可以直接下载、零样本用于 AgileX PiPER 6 关节视频的公开模型。**

最接近的三类：

| 路线 | 能否直接用 | 结论 |
|---|---|---|
| PiPER 专用关键点模型 | 未找到公开权重 | 没有 drop-in 模型 |
| RoboPose / HoRoPose / PK-ROKED | 代码/权重有，但只覆盖 Panda/Kuka/Baxter/OWI | 需要为 PiPER 重新训练或微调 |
| 人体姿态 / 通用分割 / VLM | 有，但语义不匹配 | 不能输出 PiPER 的 6 个关节 |

如果目标是“先做 Demo，不追求精度”，最现实的还是：

1. **有编码器**：编码器 q(t) 直接驱动，最稳；
2. **只有视频**：微调一个小的 PiPER 关键点模型（YOLO11-Pose nano 级别），
   不要直接套 RoboPose；
3. **暂时不训练**：先用 16 段已验证轨迹，或首帧 6 点半自动。

## 2. 候选模型

### 2.1 RoboPose（CVPR 2021）

- 项目页：https://www.di.ens.fr/willow/research/robopose/
- 代码：https://github.com/ylabbe/robopose
- 能力：单张 RGB → 已知机器人的 6D camera-to-robot pose + joint angles；
- 预训练：Panda、Kuka、Baxter、OWI；
- 训练：论文使用 44 GPU 训练，依赖 PyTorch3D / CUDA；
- 问题：**没有 PiPER 权重**；PiPER 的连杆/关节结构和训练机器人不同，
  零样本不可靠；重新训练成本高；
- 结论：研究参考价值高，不适合作为 Demo 的第一条路线。

### 2.2 HoRoPose（ECCV 2024）

- 代码：https://github.com/Oliverbansk/Holistic-Robot-Pose-Estimation
- 能力：RGB → 机器人 keypoints + pose，无需已知机器人状态；
- 预训练/数据：DREAM 数据集，Panda/Kuka/Baxter；
- 训练：单张 V100 32GB 可训练；
- 问题：**没有 PiPER 数据/权重**；需要把 PiPER URDF 接进去并生成数据；
- 结论：比 RoboPose 更适合作为“可训练框架”参考，但仍不是现成模型。

### 2.3 PK-ROKED（IEEE T-RO 2025）

- 论文：https://ieeexplore.ieee.org/document/11027473
- 能力：利用不完美运动学先验做 2D keypoint 检测 + 2D–6D 融合；
- 数据：Panda-Orb 等；
- 问题：同样没有 PiPER 权重；需要合成数据和机器人先验；
- 结论：思路可借鉴，不能直接用于 PiPER。

### 2.4 FoundationPose / 6D 物体位姿

- 能力：给定 CAD + RGB-D，估计刚性物体 6D pose；
- 问题：输出是物体位姿，不是 6 个关节角；需要深度图/CAD；
- 结论：不适用。

### 2.5 Ditto / 关节物体重建

- 能力：通过交互前后观测重建 articulated object 的关节模型；
- 问题：面向物体重建，不是“已知 PiPER 的单目关节角估计”；
- 结论：不适用。

### 2.6 人体姿态模型（YOLO-Pose / ViTPose）

- 能力：人体 17 个关键点；
- 问题：骨架语义完全不同，PiPER 没有“人肩/肘”这些定义；
- 结论：不能直接用。

### 2.7 SAM / Grounding DINO / 开放词汇检测

- 能力：分割/检测“机械臂”区域；
- 问题：不知道 6 个关节分别是什么，也没有关节顺序；
- 结论：只能作为预处理/ROI，不是关节模型。

### 2.8 多模态大模型（VLM）

- 能力：可以给首帧粗略关节位置；
- 问题：逐帧太慢、坐标精度差、时序不稳定；
- 结论：最多做首帧初始化，不能做 30fps 跟踪。

### 2.9 PiPER 编码器 / SDK

- 能力：直接读 q1..q6；
- 优点：精度最高、稳定、无需视觉训练；
- 缺点：需要硬件/同步记录；
- 结论：工程数字孪生的首选；视频只做校验。

## 3. 本地评测

### 3.1 人体姿态模型 zero-shot

在本机用 Ultralytics `yolo11n-pose.pt` 跑 PiPER 首帧：

```text
boxes = 0
keypoints = 0
```

模型只识别人，PiPER 不被识别。  
这验证了“人体姿态模型不能直接用于机械臂关节”这一点，不是调参问题。

### 3.2 Hough 圆 + 红色关节环（非学习基线）

在 `单右4` 首帧上跑 HoughCircles：

```text
检测到 44 个圆候选
6 个手工种子点中，5 个在 5–37 px 内有候选
最近的第 6 个约 50 px
```

但 44 个候选里大量是盘子、背景、机器人小车等，不能直接当 6 个关节。
需要额外的机器人 ROI、链式几何筛选、时序一致性；这不是“现成模型”，
但可以作为**无训练 fallback** 继续工程化。

### 3.3 RoboPose / HoRoPose

没有在本地强行跑 PiPER zero-shot，原因是：

- 公开权重只有 Panda/Kuka/Baxter/OWI；
- 模型输入依赖对应机器人的 URDF、anchor part 和渲染配置；
- 换 PiPER 需要重新准备机器人模型/数据，不是“下载即用”。

这不是不能试，而是试了也不代表真实可用；成本应放在 PiPER 数据/微调上。

## 4. 决策矩阵

| 方案 | 零操作 | 精度 | 成本 | 适合 Demo |
|---|---|---|---|---|
| PiPER 编码器 | 需要硬件 | 最高 | 低 | 最稳，但非纯视频 |
| 现成 PiPER 模型 | 有则零操作 | 未知 | 低 | **未找到** |
| RoboPose/HoRoPose 零样本 | 是 | 低/不可用 | 中 | 不推荐 |
| 微调 YOLO11-Pose | 是 | 中等 | 1×4090，小时级 | **推荐** |
| Hough/红色环 fallback | 是 | 低 | 低 | 可做临时 demo |
| 人工首帧 6 点 | 否 | 中 | 低 | 当前兜底 |
| 人体姿态模型 | 是 | 不适用 | 低 | 不可用 |

## 5. 建议

### 如果目标是“先看到 Demo”

优先顺序：

1. **PiPER 编码器**可用：直接做 encoder 驱动，视频做校验；
2. 没有编码器：**微调一个小关键点模型**（YOLO11-Pose nano），
   合成数据 + 少量真实标注；
3. 暂时不训练：16 段已验证轨迹 + Web 上传已知视频；
4. 想要“任意视频立刻出结果”：先做 Hough/红色环 fallback，
   但需要接受误检和人工兜底。

### 不建议

- 不要把人体姿态模型直接套到 PiPER；
- 不要为了 Demo 直接复现 RoboPose 44-GPU 训练；
- 不要把 HoRoPose 的 Panda 权重直接当 PiPER 权重；
- 不要在没有真实评测集的情况下承诺精度。

## 6. 下一步（按 Demo 优先级）

1. 确认 PiPER 是否能读编码器/SDK；
2. 若不能，准备 PiPER 合成数据 + 16 段真实视频的关键点标注；
3. 微调 YOLO11-Pose nano；
4. 用留出视频评估 PCK/检测率；
5. 接入 `tools/analyze_video.py`，保持现有 Web 上传流程不变。

## 7. 参考链接

- RoboPose 项目：https://www.di.ens.fr/willow/research/robopose/
- RoboPose 代码：https://github.com/ylabbe/robopose
- HoRoPose：https://github.com/Oliverbansk/Holistic-Robot-Pose-Estimation
- PK-ROKED：https://ieeexplore.ieee.org/document/11027473
- FoundationPose：https://github.com/NVlabs/FoundationPose
- Ditto：https://ut-austin-rpl.github.io/Ditto
- Ultralytics YOLO-Pose：https://docs.ultralytics.com/tasks/pose/
