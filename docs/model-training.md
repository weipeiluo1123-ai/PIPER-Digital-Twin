# 本地推理模型是怎么训练出来的

本文说明 `models/piper_keypoint/best.pt` 的数据、标签、训练过程、指标和复现命令。

> 目标不是训练“关节角回归模型”，而是训练一个 **PiPER 6 关键点检测器**。  
> 模型输出 P1–P6，之后由 2D 点投影角 + q0 映射得到 J1–J6。

## 1. 模型是什么

| 项目 | 内容 |
|---|---|
| 任务 | 单张 RGB → PiPER 包围框 + 6 个关键点 |
| 模型 | YOLO11n-Pose（Ultralytics） |
| 关键点 | P1 base / P2 shoulder / P3 elbow / P4 wrist / P5 tool / P6 tip |
| 输入 | 640×640 |
| 输出 | bbox + 6 个 `(x, y, visibility)` |
| 参数量 | 约 2.66M |
| 权重 | `models/piper_keypoint/best.pt`（约 5.4MB） |
| 推理 | 本地 CPU，不需要 GPU |

模型**不直接输出 J1–J6**，也不输出编码器角度。

## 2. 数据来源

### 2.1 合成数据

脚本：

```bash
python3 training/generate_synth.py \
  --out /root/autodl-tmp/synth_5k \
  --num 5000 --workers 32
```

内容：

- 官方 PiPER URDF + STL 网格；
- PyBullet `DIRECT` 渲染；
- 随机 6 个关节角；
- 随机相机：yaw / pitch / roll / distance / FOV；
- 随机桌面、墙面、光照、杂物；
- 640×640；
- 通过机器人像素占比和可见关键点过滤；
- 5000 帧中实际接受 **3125 帧**。

标签：

```text
YOLO-Pose 格式
class cx cy w h
x1 y1 v1
...
x6 y6 v6
```

6 个点来自 URDF link frame 投影：

| 点 | link |
|---|---|
| base | link 0 / base_link |
| shoulder | link 2 |
| elbow | link 3 |
| wrist | link 4 |
| tool | link 6 |
| tip | link 10（gripper_link1） |

> 合成阶段使用 STL 视觉网格，不是 DAE 纹理；它学习的是几何和关键点关系，不是真实材质。

### 2.2 真实数据

来源：

- 16 段 PiPER 视频；
- 每段首帧手动标 6 个点；
- KLT 生成逐帧 track；
- `data/track_*.json` 提供每帧 `p/boxes/q`。

脚本：

```bash
python3 training/add_library_labels.py \
  --dataset /root/autodl-tmp/piper_all \
  --repeat 5 \
  --val-ids right5,left5
```

统计：

- 16 段共约 723 个源帧；
- 每帧重复 5 次；
- 约 3615 张真实域训练图像。

标签：

- 关键点坐标归一化到 `[0,1]`；
- bbox 由 6 个框的并集生成；
- 当前真实标签的 `visibility` 统一写为 2；
- 真实标签来自 KLT track，属于**伪标签/近似标签**，不是编码器真值。

### 2.3 数据划分

#### Round 1

```text
训练：合成数据 + 14 段真实（right5/left5 留出）
验证：合成 val + right5/left5
```

注意：`right5/left5` 没有参与训练，但参与了验证/模型选择，  
所以报告里称“留出验证”，不称“独立测试集”。

#### Round 2

```text
训练：合成数据 + 全部 16 段真实
验证：合成 val
```

Round 2 用于覆盖全部 16 段；Round 1 用于泛化优先的本地默认模型。

## 3. 网络与训练配置

模型配置：

```text
training/piper-pose.yaml
nc: 1
kpt_shape: [6, 3]
```

训练脚本：

```text
training/train.py
```

核心配置：

| 参数 | 值 |
|---|---|
| epochs | Round 1: 30；Round 2: 15 |
| batch | 32 |
| imgsz | 640 |
| optimizer | AdamW |
| lr0 | 1e-3 |
| lrf | 0.01 |
| cos_lr | 是 |
| warmup_epochs | 3 |
| AMP | 是 |
| workers | 8 |
| fliplr | 0 |
| flipud | 0 |
| mosaic | 1.0 |
| close_mosaic | 10 |
| degrees | 10 |
| translate | 0.08 |
| scale | 0.35 |
| shear | 2.0 |
| hsv | h=0.015, s=0.5, v=0.3 |

`fliplr=0` 的原因：PiPER 左右镜像后的关节语义会变化，不能直接水平翻转。

## 4. 训练硬件与环境

| 项目 | 内容 |
|---|---|
| GPU | Tesla V100-PCIE-32GB |
| 系统 | Linux / AutoDL |
| Python | 3.8 |
| PyTorch | 2.4.1 + CUDA 11.8 |
| Ultralytics | 8.3.0 |
| PyBullet | 合成数据生成 |
| 训练耗时 | Round 1 约 0.32h；Round 2 约 0.16h |

训练不是在本机 Mac 上跑的；本机只做推理和验证。

## 5. 训练阶段

### 阶段 0：合成数据 baseline

- 合成 3125 帧；
- 20 epochs；
- 目的是让模型先学会“PiPER 外形 + 6 点几何”。

### 阶段 1：两段真实数据微调

- 加入 `side4` / `left3` 两段真实 track；
- 让模型见到真实域；
- 这是 Round 1 的起点 checkpoint。

### Round 1：14 段训练

- 合成 + 14 段真实；
- `right5/left5` 留出验证；
- 30 epochs；
- 本地默认 `best.pt` 使用此版本。

验证指标：

```text
Box mAP50: 0.995
Pose mAP50: 0.995
Pose mAP50-95: 0.941
```

`right5` 2D 误差（相对 KLT track）：

```text
base 13.5, shoulder 9.2, elbow 38.9,
wrist 23.3, tool 27.9, tip 34.1 px
overall mean 24.5 px, median 19.2 px
```

### Round 2：全部 16 段

- 从 Round 1 继续；
- 合成 + 全部 16 段真实；
- 15 epochs；
- 覆盖全部视角；
- 在训练集 `right5` 上约 7.4 px（拟合值，不是泛化指标）。

验证指标（synthetic val）：

```text
Pose mAP50: 0.995
Pose mAP50-95: 0.948
```

## 6. 产物

| 文件 | 说明 |
|---|---|
| `models/piper_keypoint/best.pt` | 当前本地默认，Round 1 |
| `models/piper_keypoint/round1.pt` | Round 1 原始副本 |
| `models/piper_keypoint/round2.pt` | Round 2 全量拟合版本 |

切换模型：

```bash
cp models/piper_keypoint/round2.pt models/piper_keypoint/best.pt
```

## 7. 本地推理链路

```text
models/piper_keypoint/best.pt
  → tools/piper_keypoint_infer.py
  → Ultralytics YOLO11-Pose
  → P1–P6
  → EMA 平滑
  → 2D 投影角
  → track.json
  → 前端 3D
```

推理参数：

```text
sample-fps: 15
imgsz: 640
conf: 0.25
alpha: 0.55
```

实测本机 4.4 秒视频约 **4.3 秒**完成推理。

## 8. 复现训练

完整流程：

```bash
# 1) 合成数据
python3 training/generate_synth.py \
  --out /root/autodl-tmp/synth_5k \
  --num 5000 --workers 32

# 2) 16 条 track -> 真实标签
python3 training/add_library_labels.py \
  --dataset /root/autodl-tmp/piper_all \
  --repeat 5 --val-ids right5,left5

# 3) 训练
python3 training/train.py \
  --data /root/autodl-tmp/piper_all/data.yaml \
  --epochs 30 --batch 32 --workers 8 \
  --name round1

# 4) 可选 ONNX
python3 training/export_onnx.py \
  --weights runs/round1/weights/best.pt
```

云端脚本：

```bash
bash tools/cloud/bootstrap_autodl.sh
```

## 9. 没有放进仓库的内容

- 合成图像数据集（可由脚本重新生成）；
- `runs/` 训练日志和 checkpoint；
- 原始 4K 视频（已删除）；
- 完整训练环境（用 `requirements-training.txt` 重建）。

仓库包含：

- 训练代码；
- 合成数据生成器；
- 16 条 track/首帧标注；
- 最终 `.pt` 权重；
- 指标和验证报告。

## 10. 这个训练解决了什么、没解决什么

### 解决

- 从单目 RGB 自动得到 P1–P6；
- 不再需要每次手工点关节；
- 为 16 段和相似新视频提供视觉同步；
- 本地 CPU 可推理。

### 没解决

- J1 yaw 和前后视角的深度歧义；
- 绝对关节角精度；
- 严重遮挡/极端机位；
- 编码器级真值。

真正的下一步是 **相机标定 + PnP/IK**，不是继续堆 2D 标签和训练轮数。

## 11. 相关文档

- [pipeline.md](pipeline.md) — 上传到 3D 的完整流程
- [joints.md](joints.md) — P1–P6 与 J1–J6
- [training-rounds.md](training-rounds.md) — 两轮训练记录
- [validation.md](validation.md) — 验证报告
- [roadmap.md](roadmap.md) — 下一步
