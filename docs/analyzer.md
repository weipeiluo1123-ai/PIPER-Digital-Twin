# 分析器接口（为 GPU 模型预留）

## 1. 目标流程

```text
浏览器上传视频
  → POST /api/upload
  → Node 保存 uploads/<job>-<name>.mp4
  → 启动 tools/analyze_video.py
  → jobs/<job>/result.json + track.json
  → 前端轮询 /api/jobs/<job>
  → 自动 loadEntry(entry)
  → 右侧 PiPER 3D 更新
```

用户不需要点关节、不需要跑脚本。

## 2. 当前实现：known-source + 本地模型

`tools/analyze_video.py`：

1. 读取 `data/library.json`；
2. 用上传文件名匹配 entry 的 `source` / `video` / `id`；
3. 匹配成功：复制已有 `track.json`，返回 `status: ready`；
4. 未匹配且 `models/piper_keypoint/best.pt` 存在：
   调用 `tools/piper_keypoint_infer.py` 跑 6 关键点模型，生成 `track.json`；
   再用首帧关键点形状匹配 16 个已知视角，选择对应 `q0` / `camera`；
5. 未匹配且模型不存在：返回 `status: needs_model`。

所以“已知 16 段”走高质量预生成 track；“全新视频”走本地模型。

### 视角匹配

新视频首帧 6 点与 16 条 track 的首帧归一化形状比较，选最近视角，
避免把右侧 q0 套到左侧/前/后视频上。结果写在 `analysis.matched_view`。

## 3. 未来 GPU 模型必须实现的 contract

### 输入

```text
jobs/<job>/input.mp4         上传的视频
jobs/<job>/result.json       输出
jobs/<job>/track.json        输出
```

### result.json

```json
{
  "status": "ready",
  "message": "PiPER keypoint model",
  "entry": {
    "id": "upload-<job>",
    "label": "上传 · video.mp4",
    "source": "video.mp4",
    "video": "/uploads/<job>.mp4",
    "track": "/api/jobs/<job>/track",
    "width": 720,
    "height": 672,
    "duration": 4.5,
    "q0": [3.14159, 1.0, -1.3, 0.5, 0.0, 0.0],
    "camera": {"position": [0.95, 0.78, 1.15], "target": [0, 0.3, 0], "fov": 36}
  },
  "analysis": {
    "model": "piper-keypoint-v1",
    "version": "1.0",
    "detector": "yolo-pose",
    "device": "cuda"
  }
}
```

失败时：

```json
{ "status": "failed", "message": "..." }
```

或：

```json
{ "status": "needs_model", "message": "..." }
```

### track.json

```json
{
  "source": "video.mp4",
  "width": 720,
  "height": 672,
  "fps": 30.0,
  "duration": 4.5,
  "points": ["base", "shoulder", "elbow", "wrist", "tool", "tip"],
  "samples": [{
    "t": 0.0,
    "p": [[x, y], ...],
    "boxes": [[x, y, w, h], ...],
    "q": [0, q2, q3, q4, q5, q6]
  }]
}
```

`q` 当前是 relative projected angles；未来模型可以输出**标定后的 3D 关节角**，
只要字段名和维度不变，前端无需修改。

## 4. 接入 GPU 模型的步骤

1. 在 `tools/` 新增 `piper_keypoint_model.py` 或 `piper_pose_model.py`；
2. 从 `jobs/<job>/input.mp4` 读视频；
3. 检测 2D 关节/关键点，或直接预测 q；
4. 生成 `jobs/<job>/track.json`；
5. 写 `jobs/<job>/result.json`；
6. 在 `tools/analyze_video.py` 中优先调用新模型，known-source 作为 fallback；
7. Node server 和前端不需要改。

## 5. 运行

```bash
# 项目服务器
node server.js

# 当前 adapter 的 Python 解释器
PYTHON_BIN=python3 node server.js
# 或
PYTHON_BIN=python3 node server.js
```

## 6. 当前限制

- 只解析已知的 16 段视频名；
- 未知视频返回 `needs_model`；
- 没有 GPU 推理；
- 没有自动首帧关节检测。

GPU 模型接入后，这两个限制消失，前端流程不变。
