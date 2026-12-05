# 新视频处理流程（汇报版）

## 1. 一页流程

```text
用户在 Web 选择视频
  │
  ▼
POST /api/upload
  │  server.js
  ▼
uploads/job-<id>-<filename>.mp4
  │  server.js 创建 job，启动 Python
  ▼
tools/analyze_video.py
  ├─ 文件名匹配 16 段已知视频？
  │    ├─ 是：复制预生成 track，直接 ready
  │    └─ 否：走本地模型
  ▼
tools/piper_keypoint_infer.py
  │  加载 models/piper_keypoint/best.pt（PyTorch checkpoint）
  │  逐帧/抽样检测 P1–P6
  ▼
jobs/<job>/track.json + result.json
  │
  ▼
前端轮询 /api/jobs/<job>
  │  js/app.js
  ▼
视频 + 关节框 + 曲线 + 官方 PiPER URDF 3D
```

这条流程对用户只有一步：

```text
选择视频 → 等几秒 → 右侧 3D 自动出现
```

---

## 2. 两种输入路径

### A. 已知 16 段

```text
上传文件名
  → 匹配 data/library.json 的 source/video/id
  → 复制对应 data/track_<id>.json
  → 复用 datasets/piper_videos/<id>.mp4
  → job ready
  → 前端 loadEntry
```

特点：

- 不需要模型；
- 轨迹是预生成的 KLT track；
- 切换即用、最稳定；
- 用于 Demo 的 16 段输入。

### B. 全新视频

```text
文件名不匹配
  → models/piper_keypoint/best.pt
  → 检测 6 个视觉点 P1–P6
  → 平滑 + 投影角 → track.json
  → 首帧形状匹配 16 个已知视角
  → 选择对应 q0 / camera
  → job ready
  → 前端 loadUploadedEntry
```

特点：

- 自动、不需要人工标点；
- 上传结果只显示当前一次，不加入默认 16 段下拉；
- 属于视觉代理，不保证绝对关节角。

### C. 没有模型

```text
未知视频 + 没有 best.pt
  → needs_model
  → 前端显示提示
```

---

## 3. 每个文件/目录的作用

| 文件/目录 | 作用 |
|---|---|
| `view3d.html` | 主页面：视频、框、3D、曲线、上传、相机 |
| `js/app.js` | 浏览器主逻辑：主时钟、采样、框、曲线、上传、轮询、3D 更新 |
| `js/piper-model.js` | 解析 URDF、加载 DAE、构建关节树、设置关节角、关节/末端标记 |
| `server.js` | 静态服务、MP4 Range、`/api/upload`、job 状态、track 路由、seed 接口 |
| `data/library.json` | 16 个输入的注册表：视频、track、q0、相机 |
| `data/track_*.json` | 预生成轨迹：每帧 `t/p/boxes/q` |
| `datasets/piper_videos/*.mp4` | 16 段 720p 演示视频（独立数据集） |
| `models/piper/piper_with_gripper.urdf` | 官方 PiPER 关节树、轴、限位、网格引用 |
| `models/piper/meshes/*.dae/.stl` | 官方视觉/碰撞网格 |
| `models/piper_keypoint/best.pt` | 当前本地 6 关键点模型权重 |
| `models/piper_keypoint/round1.pt` | 留出验证版本 |
| `models/piper_keypoint/round2.pt` | 16 段全量拟合版本 |
| `tools/analyze_video.py` | 上传分析适配器：已知 track / 模型 / 无模型 |
| `tools/piper_keypoint_infer.py` | 加载 `.pt`，对视频推理，生成 `track.json` |
| `training/generate_synth.py` | 合成 PiPER 图像 + 6 点标签 |
| `training/add_library_labels.py` | 16 条 track → YOLO-Pose 真实标签 |
| `training/train.py` | 训练/微调 YOLO11-Pose，产出 `.pt` |
| `training/export_onnx.py` | 可选：`.pt` → `.onnx` |
| `annotations/batch-seeds.json` | 16 段首帧 6 点原始标注 |
| `jobs/<job>/track.json` | 本次分析的轨迹结果 |
| `jobs/<job>/result.json` | 本次分析的 entry / 状态 |
| `jobs/index.ndjson` | 后端上传记录（前端不展示） |
| `uploads/` | 用户上传的原始视频（运行时） |
| `outputs/validation.json` | 静态验证报告 |
| `outputs/browser_validation.json` | 浏览器验证报告 |

---

## 4. `.pt` 文件到底是什么

`.pt` 是 **PyTorch checkpoint**，不是视频，也不是 URDF。

本项目里的 `best.pt` 包含：

- YOLO11-Pose 网络权重；
- 6 个关键点的输出头配置；
- 训练后的参数；
- 推理所需的模型元数据。

加载方式：

```python
from ultralytics import YOLO
model = YOLO("models/piper_keypoint/best.pt")
result = model.predict(frame, imgsz=640, conf=0.25)
```

模型输出：

```text
PiPER 的 bounding box
P1 base
P2 shoulder
P3 elbow
P4 wrist
P5 tool
P6 tip
每个点的置信度
```

**它不直接输出 J1–J6 关节角。**  
J1–J6 是后面由 2D 点 → 投影角 → q 映射得到的。

`.pt` 只在本地 Python 推理时使用，不会发给浏览器。  
训练在云端产出 `.pt`，下载回本地即可；普通上传推理不需要 GPU。

---

## 5. track.json 的数据结构

```json
{
  "source": "new_video.mp4",
  "width": 720,
  "height": 1280,
  "fps": 15,
  "duration": 4.4,
  "points": ["base", "shoulder", "elbow", "wrist", "tool", "tip"],
  "samples": [
    {
      "t": 0.0,
      "p": [[x1, y1], ["..."], [x6, y6]],
      "boxes": [[x, y, w, h], "..."],
      "q": [0, q2, q3, q4, q5, q6]
    }
  ]
}
```

- `p`：P1–P6 的像素坐标；
- `boxes`：视频上的框；
- `q`：**相对投影角**，不是编码器绝对关节角；
- `q0`：library 里的基准姿态；
- 前端最终：

```text
q_i = q0_i + gain * (track_q_i - track_q_i(0))
```

---

## 6. 浏览器端如何同步

`js/app.js` 的关键函数：

| 函数 | 作用 |
|---|---|
| `loadEntry` | 加载 16 段已知输入 |
| `loadUploadedEntry` | 加载本次上传结果，不加入默认列表 |
| `sampleAt(t)` | 按视频时间插值 `p/boxes/q` |
| `mapToPiper` | 投影角 + q0 + gain → J1–J6 |
| `drawBoxes` | 在视频 canvas 上画 P1–P6 框 |
| `drawChart` | 画 6 行投影角曲线 |
| `setJointValues` | 把 q 写进 URDF 关节 |
| `updateTrail` | 末端轨迹 |
| `update` | 视频时间 → 框/曲线/3D 的统一入口 |

视频是唯一主时钟：

```text
video.currentTime
  → sampleAt
  → q
  → URDF
  → Three.js
```

播放、暂停、拖动、倍速都只操作视频，其他面板跟随。

---

## 7. 为什么有 P1–P6 和 J1–J6 两套编号

- **P1–P6**：视觉跟踪点  
  `base, shoulder, elbow, wrist, tool, tip`
- **J1–J6**：PiPER 真实 revolute joints  
  `joint1..joint6`

它们不是一一对应：

- J1/J2 原点重合；
- J4/J5 原点也重合；
- P5 是工具根，P6 是夹爪尖，不是 J5/J6；
- 3D 青色球是关节原点，黄色球是夹爪末端。

详见 [joints.md](joints.md)。

---

## 8. 本地 / 云端

```text
普通上传推理：本地 Mac + best.pt，不需要 GPU
模型训练：临时租卡，训练完下载 best.pt，释放实例
```

实测本机 4.4 秒视频约 **4.3 秒**完成推理。

---

## 9. 当前边界

- 只对同类型、单臂可见的 PiPER 视频比较稳；
- 新机位、严重遮挡、极端视角可能失败；
- J1 yaw 和前后视角存在单目 2D 深度歧义；
- 不是编码器级关节角，不能做精度验收；
- 真精度需要相机标定 + PnP/IK 或多视角/编码器。
