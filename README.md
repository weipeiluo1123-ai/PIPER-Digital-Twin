# PiPER-Digital-Twin

**仓库**：[github.com/weipeiluo1123-ai/PIPER-Digital-Twin](https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin)  
![validate](https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin/actions/workflows/validate.yml/badge.svg)

> 单目 RGB 视频驱动的 **AgileX PiPER 6-DOF** 机械臂视觉数字孪生 Demo。  
> 视频、关节框、关节曲线和官方 URDF 3D 模型共用一条时间轴。

![PiPER Digital Twin](docs/preview_full.png)

### 左真实视频 / 右 3D 同步对比

[![左真实视频 / 右 3D](docs/side_by_side.jpg)](docs/side_by_side.mp4)

> 点击缩略图打开 `docs/side_by_side.mp4`（约 4.7 秒，10 fps，屏幕同步录制）。

## 这是什么

给定一段 PiPER 机械臂运动视频，项目会：

1. 读取视频帧；
2. 检测/加载 6 个视觉关键点；
3. 生成逐帧 `track.json`；
4. 把轨迹映射到 J1–J6；
5. 驱动官方 PiPER URDF 的 3D 模型，与视频同步播放。

它支持两类输入：

- **内置 16 段**：预生成轨迹，切换即用；
- **新视频**：本地 `models/piper_keypoint/best.pt` 自动推理。

> **定位：视觉代理（visual proxy），不是编码器/标定级关节角测量。**  
> 当前 2D 关键点模型能提供视觉同步，但绝对关节角、J1 yaw、前后视角方向仍有误差。

---

## 快速开始

### 环境要求

| 依赖 | 要求 |
|---|---|
| Node.js | 18+（运行服务）；22+ 用于浏览器冒烟测试 |
| Python | 3.10 / 3.11 |
| 浏览器 | Chrome / Edge，支持 WebGL |
| GPU | **不需要**（普通上传推理在 CPU） |
| 磁盘 | 约 100MB（含 16 段 720p 视频和权重） |

### macOS / Linux

```bash
git clone https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin.git PiPER-Digital-Twin
cd PiPER-Digital-Twin

python3 -m pip install -r requirements.txt

node server.js
```

打开：

```text
http://localhost:8766/
```

### Windows

```powershell
git clone https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin.git PiPER-Digital-Twin
cd PiPER-Digital-Twin

python -m pip install -r requirements.txt

node server.js
```

Windows 下 `server.js` 会自动使用 `python` 启动分析器。

如果 Python 不在 PATH：

```powershell
$env:PYTHON_BIN = "C:\Path\To\python.exe"
node server.js
```

更多 Windows 细节见 [docs/windows.md](docs/windows.md)。

### 第一次使用

1. 打开 `http://localhost:8766/`；
2. 顶部“视频”下拉选择 16 段内置视频；
3. 或点击 **“上传分析”**，选择一个新的 PiPER 视频；
4. 等待状态变成 **“解析完成 · 已加载”**；
5. 视频、关节框、曲线和右侧 3D 会同步播放。

上传结果只显示当前一次，不会加入默认 16 段下拉。

---

## 你应该看到什么

| 区域 | 内容 |
|---|---|
| 左侧 | 机械臂视频 + P1–P6 关节/连杆框 |
| 右侧 | 官方 PiPER URDF 3D 模型 |
| 底部 | P1–P6 投影角曲线 + 当前帧 |
| 右上 | 当前真实关节角 J1–J6 |
| 场景工具 | 重置视角、同步视角、同步增强 |

> **P1–P6 是视觉跟踪点**：base / shoulder / elbow / wrist / tool / tip。  
> **J1–J6 是真实关节角**：joint1..joint6。两者不是一一对应。  
> 详见 [docs/joints.md](docs/joints.md)。

---

## 复现验证

先确保服务器已启动。

```bash
# 1) 静态资产 / 轨迹 / URDF
python3 tools/validate_project.py

# 2) 浏览器冒烟测试（需要 Chrome）
node tools/smoke_browser.mjs

# 3) 上传 API（服务器需运行）
python3 tools/test_upload_api.py
```

Windows 下把 `python3` 换成 `python`。

预期结果：

| 检查 | 预期 |
|---|---|
| `outputs/validation.json` | `"ok": true`，约 5383 项 |
| `outputs/browser_validation.json` | `"ok": true`，19/19 |
| `outputs/upload_validation.json` | 已知视频 `ready`，未知视频 `ready` |
| 页面 | 16 段可切换，上传后 3D 自动加载 |

> `smoke_browser.mjs` 需要 Node 22+（使用全局 WebSocket）和 Chrome；  
> 没有 Chrome 时设置 `CHROME_BIN`。

---

## 它是怎么工作的

```text
上传视频
  → server.js 保存到 uploads/
  → analyze_video.py
      ├─ 已知 16 段：复用 data/track_<id>.json
      └─ 新视频：piper_keypoint_infer.py 加载 best.pt
  → jobs/<job>/track.json
  → 前端轮询 /api/jobs/<job>
  → sampleAt(t) → P1–P6 / boxes / q
  → mapToPiper → J1–J6
  → Three.js + 官方 PiPER URDF
```

### `.pt` 是什么

`models/piper_keypoint/best.pt` 是 **PyTorch checkpoint**，即模型权重，不是视频，也不是 URDF。

- 它输出 **P1–P6** 六个 2D 关键点；
- 不直接输出 J1–J6；
- 只在本地 Python 推理时加载；
- 普通推理不需要 GPU；
- 训练才需要云端显卡。

完整说明见 [docs/pipeline.md](docs/pipeline.md)。

---

## 输入模式

| 输入 | 处理方式 | 是否需要 GPU |
|---|---|---|
| 16 段内置视频 | 预生成 `track.json` | 不需要 |
| 新 PiPER 视频 | 本地 `.pt` 推理 → 生成 track | 不需要 |
| 没有 `best.pt` | 返回 `needs_model` | — |
| 训练/微调 | 云端 GPU | 需要 |

---

## 数据与模型

| 路径 | 内容 |
|---|---|
| `datasets/piper_videos/` | 16 段 720p 演示视频，约 26MB |
| `data/library.json` | 16 个输入的注册表（视频/track/q0/相机） |
| `data/track_*.json` | 16 条预生成轨迹 |
| `models/piper/` | 官方 PiPER URDF + DAE/STL 网格 |
| `models/piper_keypoint/best.pt` | 当前本地 6 关键点模型 |
| `models/piper_keypoint/round1.pt` | 留出验证版本 |
| `models/piper_keypoint/round2.pt` | 16 段全量拟合版本 |

原始 4K 视频 **不包含在仓库**；如果要做更高分辨率训练，需要重新提供原片。

---

## 项目结构

```text
PiPER-Digital-Twin/
├── view3d.html / annotate*.html   页面
├── js/                            前端逻辑（app.js, piper-model.js）
├── server.js                      静态服务 / 上传 / job / seed API
├── data/                          library.json + 16 track
├── datasets/piper_videos/         16 段 720p 演示视频
├── models/piper/                  官方 URDF/DAE/STL
├── models/piper_keypoint/         .pt 权重
├── tools/                         推理、KLT、验证、cloud 脚本
├── training/                      合成数据、标签、训练
├── docs/                          技术文档
└── uploads/ jobs/                 运行时临时目录（不入库）
```

完整结构见 [docs/project-structure.md](docs/project-structure.md)。

---

## 文档导航

| 文档 | 内容 |
|---|---|
| [docs/pipeline.md](docs/pipeline.md) | 上传 → `.pt` → track → 3D 全流程与文件作用 |
| [docs/joints.md](docs/joints.md) | J1–J6、P1–P6、局部轴、同点关节 |
| [docs/architecture.md](docs/architecture.md) | 模块、时间模型、坐标与映射 |
| [docs/local-cloud.md](docs/local-cloud.md) | 本地推理 / 云端训练 / 按需租卡 |
| [docs/windows.md](docs/windows.md) | Windows 安装与路径 |
| [docs/git-setup.md](docs/git-setup.md) | 建仓库、Git LFS、发布 |
| [docs/validation.md](docs/validation.md) | 验证报告 |
| [docs/model-training.md](docs/model-training.md) | 本地推理模型如何训练、数据和标签 |
| [docs/training-rounds.md](docs/training-rounds.md) | 两轮微调记录 |
| [docs/pretrained-survey.md](docs/pretrained-survey.md) | 现成 PiPER 模型调研 |
| [docs/audit.md](docs/audit.md) | 本次项目梳理记录 |

---

## 已实现 / 未实现

### 已实现

- 16 段视频切换；
- 官方 PiPER URDF + DAE 加载；
- 视频主时钟同步；
- P1–P6 框与投影角曲线；
- 新视频本地上传 + `.pt` 推理；
- 上传结果不加入默认下拉；
- 同步视角、相机预设、末端轨迹；
- 两轮模型微调。

### 未实现 / 有限制

> 更完整的优先级和下一步见 [docs/roadmap.md](docs/roadmap.md)。

- 不是编码器级关节角；
- J1 base yaw 当前近似固定；
- 前后视角存在单目深度/方向歧义；
- 新机位、严重遮挡时可能失败；
- 原始 4K 数据不在仓库；
- 没有多视角同步/标定。

---

## 常见问题

| 问题 | 处理 |
|---|---|
| 端口 8766 被占用 | `PORT=8767 node server.js`（Windows 用 `$env:PORT=8767`） |
| Python 找不到 | 设置 `PYTHON_BIN` |
| Chrome 找不到 | 设置 `CHROME_BIN` |
| 视频不播放 | 确认 H.264/WebM；浏览器支持 |
| 上传后 `needs_model` | 确认 `models/piper_keypoint/best.pt` 存在 |
| 3D 姿态不理想 | 当前是视觉代理；见“未实现/有限制” |
| Windows 训练脚本跑不了 | `tools/cloud/*.sh` 是 Linux 脚本；用 WSL/Git Bash 或 AutoDL |

---

## 引用

如果这个项目对你的工作有帮助，请引用：

```text
PiPER-Digital-Twin contributors. PiPER-Digital-Twin: video-driven digital twin demo.
https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin
```

机器可读引用信息见 [CITATION.cff](CITATION.cff)。

## 第三方与许可

| 内容 | 说明 |
|---|---|
| 项目代码 | MIT（见 [LICENSE](LICENSE)） |
| PiPER URDF/网格 | AgileX 官方资源，见 `models/piper/NOTICE.md` |
| Three.js / ColladaLoader | MIT，见 `vendor/THREE-LICENSE.txt` |
| 16 段演示视频 | 本人实验环境，仅用于展示 |
| `*.pt` 权重 | 基于合成数据 + 本数据集微调，再分发前确认许可 |

上传 GitHub 前请阅读 [docs/github-release.md](docs/github-release.md)。

---

## 状态

- 静态检查：**5383 项通过**
- 浏览器：**19/19 通过**
- Windows：已在实机复现成功
- 16 段 library 全部加载
- 新视频本地推理：可用
- 当前默认模型：`models/piper_keypoint/best.pt`
