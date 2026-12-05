# 项目结构

## 1. 一句话定位

`PiPER Digital Twin` 是一个**本地运行的 PiPER 视频数字孪生 Demo**：

```text
视频输入 → 关节/姿态解析 → q(t) → 官方 PiPER URDF → Three.js 3D
```

它包含两套输入：

- **已验证输入**：16 段视频 + 预生成 track，切换即用；
- **未知输入**：上传新视频，走本地 6 关键点模型推理。

## 2. 目录树

```text
PiPER-Digital-Twin/
├── index.html                 项目首页
├── view3d.html                视频 + 关节框 + 3D + 曲线主页面
├── annotate.html              单段首帧 6 点标注
├── annotate_batch.html        16 段批量首帧标注
├── server.js                  静态服务、Range、upload/job API、seed API
├── package.json
│
├── css/
│   └── style.css
├── js/
│   ├── app.js                 时间轴、框、曲线、模型、上传/轮询、相机
│   ├── piper-model.js         URDF 解析 + DAE 加载 + 关节树
│   ├── annotate.js            单段标注
│   └── annotate_batch.js      批量标注
│
├── data/
│   ├── library.json           16 个输入的注册表（视频/track/q0/相机）
│   └── track_*.json           16 条预生成轨迹（KLT/标注）
│
├── datasets/
│   ├── README.md              数据集说明
│   └── piper_videos/          16 段 720p 视频
│       ├── piper_view.mp4     side4（单右4）720×736
│       ├── piper_left3.mp4    left3（单左3）720×672
│       └── piper_*.mp4        其余 14 段 720×1280
│
├── models/
│   ├── piper/                 官方 PiPER URDF + DAE/STL 网格
│   └── piper_keypoint/
│       ├── best.pt            当前本地推理模型（Round 1，泛化优先）
│       ├── round1.pt          留出验证版本
│       └── round2.pt          16 段全量拟合版本
│
├── configs/                   首帧种子点（单段 + 批量）
├── annotations/
│   └── batch-seeds.json       你提交的 16×6 个首帧点
│
├── tools/
│   ├── track_joints.py        KLT + 背景稳像
│   ├── build_web_data.py      CSV → track JSON + library 注册
│   ├── make_demo_video.py     浏览器视频转码（side4）
│   ├── analyze_video.py       上传分析适配器（已知 track / 模型）
│   ├── piper_keypoint_infer.py 本地 6 关键点模型推理
│   ├── validate_project.py    静态资产/轨迹/URDF 验证
│   ├── smoke_browser.mjs      浏览器冒烟测试
│   ├── test_upload_api.py     上传 API 测试
│   ├── calibrate_q0.py        q0/相机诊断优化
│   └── cloud/                 同步/训练/拉权重脚本
│
├── training/
│   ├── generate_synth.py      PyBullet 合成数据
│   ├── add_library_labels.py  16 段 track → YOLO-Pose 标签
│   ├── train.py               YOLO11-Pose 训练/微调
│   ├── export_onnx.py         ONNX 导出（可选）
│   └── infer_preview.py       16 段首帧可视化评测
│
├── outputs/                   跟踪 CSV/JSON、验证报告、对比图
├── uploads/                   运行时上传视频（不入库）
├── jobs/                      运行时分析任务（不入库）
├── vendor/                    Three.js/ColladaLoader/OrbitControls
└── docs/
    ├── README.md              文档索引
    ├── project-structure.md   本文件
    ├── local-cloud.md         本地/云端
    ├── github-release.md      发布清单
    └── ...
```

## 3. 3D 标记

青色球 = 关节原点，黄色球 = 夹爪末端；J1/J2 原点重合时会少一个可见青点，
因此额外绘制了 base_link 原点标记。

## 4. 模块职责

### 前端

| 文件 | 职责 |
|---|---|
| `js/app.js` | 主时钟、`sampleAt(t)`、框、曲线、相机、上传/轮询、模型驱动 |
| `js/piper-model.js` | 解析 URDF，加载 DAE，按 joint axis 设置四元数 |
| `annotate_batch.js` | 多视频首帧点选、localStorage 恢复、提交 seed |
| `view3d.html` | 页面结构、上传按钮、同步视角开关、增强滑块 |

### 后端

| 文件 | 职责 |
|---|---|
| `server.js` | 静态服务、MP4 Range、`POST /api/upload`、job 状态、seed 提交 |
| `analyze_video.py` | 分析适配器：已知视频 → track；未知 → 模型；无模型 → `needs_model` |
| `piper_keypoint_infer.py` | 本地 6 关键点模型推理，写 track JSON |

### 数据

| 文件 | 职责 |
|---|---|
| `data/library.json` | 输入清单；前端动态下拉，不硬编码视频 |
| `data/track_*.json` | 每段视频的 `t/p/boxes/q` |
| `annotations/batch-seeds.json` | 16 段首帧标注原始数据 |

### 训练

| 文件 | 职责 |
|---|---|
| `training/generate_synth.py` | 合成 PiPER 图像 + 6 点标签 |
| `training/add_library_labels.py` | 把 16 条 track 转为真实域标签 |
| `training/train.py` | YOLO11-Pose 微调 |
| `models/piper_keypoint/*.pt` | 训练产物；本地推理用 |

## 5. 数据流

### 已知 16 段

```text
data/library.json
  → loadEntry(id)
  → fetch data/track_<id>.json
  → video + 框 + 曲线 + 3D
```

### 未知新视频

```text
上传视频
  → POST /api/upload
  → jobs/<job>/input
  → analyze_video.py
  → piper_keypoint_infer.py
  → jobs/<job>/track.json
  → /api/jobs/<job>
  → 前端自动 loadEntry
  → 3D
```

## 6. 运行产物

以下目录是运行时数据，不建议提交到 Git：

- `uploads/`
- `jobs/`
- `outputs/*.png`、`outputs/*.jpg`

保留：

- `data/`
- `datasets/piper_videos/`
- `models/`
- `configs/`
- `annotations/`
- `docs/`
- `training/`
- `tools/`
