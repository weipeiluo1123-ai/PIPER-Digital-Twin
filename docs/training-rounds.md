# PiPER 关键点模型微调记录

> 完整数据/标签/网络/复现说明见 [model-training.md](model-training.md)。

## 1. 数据

### 合成数据

- 生成器：`training/generate_synth.py`
- 5000 帧，接受 3125 帧
- 640×640，PyBullet + PiPER STL URDF
- 随机 q、相机、桌面/背景/光照/遮挡
- 标签：6 个关节点 + bbox + visibility

### 真实数据

16 段已验证 track（`data/track_*.json`）转成 YOLO-Pose 标签：

- 723 个源帧
- 每帧重复 5 次，约 3615 张真实图
- 第一轮：`right5` / `left5` 作为验证，其余 14 段训练
- 第二轮：16 段全部训练

## 2. Round 1

- 起点：`runs/realft/weights/best.pt`（2 段真实数据微调）
- 数据：synthetic + 14 段真实
- 30 epochs，640，batch 32，V100 32GB
- 训练耗时：约 0.32 h

验证集（synthetic + right5/left5）：

```text
Box mAP50: 0.995
Pose mAP50: 0.995
Pose mAP50-95: 0.941
```

留出视频 `right5` 的 2D 关键点误差（相对 KLT track）：

```text
mean per joint: base 13.5, shoulder 9.2, elbow 38.9,
                wrist 23.3, tool 27.9, tip 34.1 px
overall mean: 24.5 px, median 19.2 px
```

对比之前 2 段微调模型：overall 45.5 px → 24.5 px。

## 3. Round 2

- 起点：Round 1 `best.pt`
- 数据：synthetic + 全部 16 段真实
- 15 epochs
- 训练耗时：约 0.16 h
- 验证集（synthetic）：Pose mAP50 ≈ 0.995，Pose mAP50-95 ≈ 0.948
- 在训练集 `right5` 上：2D 误差约 7.4 px（属于拟合值，不是泛化指标）

Round 2 覆盖全部 16 段，适合作为“已知视频”的高拟合模型；  
本地 `best.pt` 默认保留 Round 1，因为 Round 1 在留出视频 `right5` 上的
24.5 px 才是更可信的泛化指标。

## 4. 新视频的视角/q0 选择

模型输出 6 点后，`analyze_video.py` 会用首帧形状匹配 16 个已知视角，
选择最接近的 `q0` / `camera`，避免左右/前后视角用错基准姿态。

## 5. 本地接入

```text
models/piper_keypoint/best.pt
  → tools/piper_keypoint_infer.py
  → jobs/<job>/track.json
  → /api/jobs/<job>
  → 前端自动加载
```

上传一个未知文件名视频时：

```text
jobStatus: 解析完成 · 已加载
video: /uploads/<job>-new_video.mp4
track: /api/jobs/<job>/track
```

## 6. 当前限制

- 2D 关键点模型，不是编码器真值；
- 相似机位/光照下可用，新机位需补数据；
- tip 的误差通常最大；
- 部分手工种子 tool/tip 重合，会影响标签质量；
- 工程级精度仍需相机标定/IK 或编码器。
