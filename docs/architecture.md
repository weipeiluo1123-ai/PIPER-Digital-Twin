# PiPER Digital Twin 技术架构

## 1. 目标与边界

目标：在浏览器里把一段机械臂视频、关节框、关节曲线和 PiPER 三维模型放在同一
时间轴上，验证“视频 → 2D 关节框 → 投影角 → URDF 关节 → 3D 模型”的完整链路。

边界：

- 当前是 **visual proxy**，不是标定后的关节角测量；
- 单视角；内置 16 段已验证视频（右 1–6、左 1–6、前 1–2、后 1–2）；
- Web 上传已打通；当前 adapter 只解析已知视频，任意新视频需要 PiPER 检测模型；
- 2D 框来自离线 KLT，不是实时检测；
- 没有编码器真值，不能给角度 MAE；
- q0 的偏移/符号是逐视频手工调过的，不是标定。

## 2. 模块

```text
index.html / view3d.html
        │
        ├── css/style.css
        ├── data/library.json        输入清单（动态加载，不锁死视频）
        ├── js/app.js                主时钟、框、曲线、模型驱动、上传/轮询
        ├── js/piper-model.js        URDF 解析 + DAE 加载 + 关节树
        ├── server.js                静态服务 + upload/job API
        ├── tools/analyze_video.py   分析适配器（可替换为 GPU 模型）
        └── vendor/                  Three.js r160 + ColladaLoader + OrbitControls
```

### `data/library.json`

输入清单，结构：

```json
{
  "robot": "agx_piper",
  "entries": [
    {"id": "side4", "video": "datasets/piper_videos/piper_view.mp4", "track": "data/track_side4.json"},
    {"id": "right1", "video": "datasets/piper_videos/piper_right1.mp4", "track": "data/track_right1.json"},
    {"id": "left1", "video": "datasets/piper_videos/piper_left1.mp4", "track": "data/track_left1.json"}
  ]
}
```

前端启动时 `fetch('./data/library.json')`，动态生成视频下拉；新增视频只需要
新增 track JSON 和一条 library entry，不需要改 `app.js`。

### 上传 / job / 分析

```text
POST /api/upload
  → uploads/<job>-<name>.mp4
  → spawn tools/analyze_video.py
  → jobs/<job>/result.json + track.json
  → GET /api/jobs/<job>
  → frontend pollJob()
  → library.entries.push(result.entry)
  → loadEntry()
```

- `analyze_video.py` 先匹配 16 段已知视频，复制已有 track；
- 未知视频且 `models/piper_keypoint/best.pt` 存在时，调用 `piper_keypoint_infer.py`；
- 没有模型才返回 `needs_model`；
- 模型只写同样的 `result.json` + `track.json`，server 和前端不改；
- 完整 contract 见 [analyzer.md](analyzer.md)。

### track JSON

由 `tools/build_web_data.py` 生成，结构：

```js
{
  source: 'piper_view.mp4',
  width: 720, height: 736, fps: 30, duration: 4.733,
  points: ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip'],
  samples: [{
    t: 0.0,
    p: [[x, y], ...],       // 6 个关节点中心（裁剪视频坐标）
    boxes: [[x, y, w, h], ...],
    q: [0, q2, q3, q4, q5, q6]  // 相对投影角（rad）
  }]
}
```

### `js/app.js`

- `library` / `activeEntry`：从 `data/library.json` 动态读取；不再硬编码视频；
- `loadEntry(id)`：fetch 对应 track JSON，切换视频/轨迹/相机，rebind 后自动播放；
- `uploadVideo(file)` / `pollJob(id)`：上传视频、轮询 job、成功后自动加入下拉并加载；
- `applyCameraPreset()`：应用预设相机；`同步视角` 勾选时禁用 OrbitControls，
  取消后可自由旋转；
- `sampleAt(t)`：按时间二分查找并线性插值 `p/boxes/q`；
- `mapToPiper(sample)`：投影角 + 每预设 `q0` + 同步增强 gain → PiPER 关节角；
- `drawBoxes`：在视频 canvas 上画 J1–J6 框；
- `drawChart`：6 行独立缩放的投影角曲线；
- `update()`：视频时间 → 采样 → 框 → 曲线 → 3D；
- `animate()`：`requestAnimationFrame` 循环。

### `js/piper-model.js`

- `parseRobot`：读取 URDF link 的 visual DAE，ColladaLoader 加载；
- `constructKinematicTree`：按 joint parent/child 建 Three.js group；
  - joint origin → frame；
  - revolute/continuous → rotator group；
  - fixed/prismatic → 直接挂 child；
- `setJointValues`：按 axis 设置 `rotator.quaternion`；
- 关节处加亮色球标记，夹爪末端加黄色探针，便于观察运动；
- 整个模型从 URDF 的 Z-up 转到 Three.js 的 Y-up。

## 3. 时间模型

视频是唯一主时钟：

```text
t = min(video.currentTime, track.duration)
sample = sampleAt(t)
q = mapToPiper(sample)
setJointValues(model, q)
```

- 视频 `muted autoplay loop`；
- 播放/暂停/拖动/倍速只操作 video；
- 轨迹采样约 15 Hz，采样点之间线性插值；
- 渲染循环 60 fps；
- `timeupdate`/`seeked` 也会调用 `update()`，避免暂停时画面不刷新。

## 4. 2D 跟踪与稳像

`tools/track_joints.py`：

1. 读取 `configs/piper_sideview_6.json` 的首帧 6 个种子点；
2. 每个种子点周围提取角点；
3. LK 前后向光流，剔除 FB 误差大的点；
4. 背景特征估计 affine，累计到首帧，得到稳定坐标；
5. 每 4 帧输出一个样本（原图坐标 + 稳定坐标 + 跟踪状态）。

`tools/build_web_data.py`：

- 用稳定坐标计算相邻连杆方向，得到相对投影角；
- 用原图坐标生成视频框；
- 输出 `data/track_*.json`，并默认把 entry 注册到 `data/library.json`。

## 5. 投影角到 PiPER 关节的映射

当前映射是**手工视觉对齐**，不是标定：

```js
side4 Q0 = [Math.PI, 1.47, -1.22, 0.79, -0.03, 0.04]
left3 Q0 = [Math.PI, 0.92, -1.35, 0.55, 0.10, 0.00]
gain = 0.5..2.5 (default 1.35)
q_i = clamp(Q0[i] + gain * (track_q_i - track_q_i(0)), limit_i)
```

- J1 加 π，让模型从“向右”翻到视频中的“向左”；
- J2–J6 用首帧相对角，保持运动趋势；
- `gain` 是“同步增强”滑块，让虚拟运动更明显；它不是精度参数。

这不是物理标定，换视频/机位必须重新标定。

## 6. 3D 模型

- 官方 PiPER URDF + DAE；
- 13 个 link，6 个 revolute joint，AGX 夹爪；
- 模型资源在 `models/piper/`，`piper_with_gripper.urdf` 使用相对 `meshes/` 路径；
- 夹爪关节是 prismatic，但当前按固定连接处理，不做开合动画。

## 7. 失败处理

- 切换预设时先 `pause/load`，再在 `loadedmetadata` 后 `currentTime=0` 并自动播放；
- 视频加载失败：占位层显示错误；
- 自动播放被阻止：显示提示，播放按钮可手动启动；
- 模型加载失败：左上角 `modelStatus` 显示错误，页面不崩溃；
- DAE 加载失败：对应 link 为空，但页面继续运行；
- 轨迹为空：`sampleAt` 返回零样本，避免异常；
- `update()` 在 renderer 未初始化时跳过渲染。

## 8. 服务端

`server.js`：

- 静态文件服务；
- `POST /api/upload`：接收原始视频 body，保存、创建 job、启动分析器；
- `GET /api/jobs/:id`：job 状态 / result；
- `GET /api/jobs/:id/track`：分析产出的 track；
- `GET /api/health`；
- MIME 覆盖 html/js/css/json/urdf/dae/stl/mp4；
- 视频和 GLB 支持 HTTP Range；
- 路径限制在项目目录内；
- 默认端口 8766，`PORT`/`PYTHON_BIN` 可覆盖。

## 9. 扩展点

要把 visual proxy 变成工程数字孪生：

1. 用编码器 JSON 替换 track JSON 的 `q`，保留视频做校验；
2. 把 `tools/analyze_video.py` 的 known-source 分支替换为 PiPER 关键点模型；
3. 用相机标定 + IK/因子图替换手工 `Q0` 映射；
4. 用 YOLO-Pose/关键点模型替换离线 KLT；
5. 多相机同步后接入三角化；
6. 状态层输出 `source`、`timestamp`、`confidence`，前端分开显示
   `vision_estimated` 与 `encoder`。
