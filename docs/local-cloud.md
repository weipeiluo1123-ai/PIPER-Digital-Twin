# 本地 / 云端分工

## 1. 先给结论

| 你要做的事 | 在哪 | 需要 GPU 吗 |
|---|---|---|
| 上传一个已知 16 段视频 | 本地 | 不需要 |
| 上传一个新视频，自动出 3D | 本地 | 不需要 |
| 训练 / 微调关键点模型 | 云端 | 需要 |
| 批量评测、生成大量合成数据 | 云端 | 建议 |
| 云端实时推理服务 | 云端 | 需要，但**不是 Demo 必需** |

**普通使用只跑本地，不需要租卡。**

实测本机（Mac）对一个 4.4 秒视频做模型推理：

```text
模型：models/piper_keypoint/best.pt
视频：datasets/piper_videos/piper_right5.mp4
采样：15 fps
耗时：约 4.3 秒
```

所以上传后等几秒即可在右侧看到 3D，不需要 GPU。

## 2. 本地是“唯一源”

建议把本地项目作为 source of truth：

```text
本地保留：
  code / docs
  data/library.json
  data/track_*.json
  configs/
  annotations/batch-seeds.json
  datasets/piper_videos/
  models/piper_keypoint/best.pt
  training/ 脚本
```

AutoDL 只是**可丢弃的训练机**：

```text
云端临时：
  环境
  合成数据（可重新生成）
  runs/checkpoints
  训练日志
```

训练完把 `best.pt` 下载回本地，就可以释放实例。  
这样不会出现“云服务器一关，项目就没了”的问题。

## 3. 新视频的本地处理流程

```text
浏览器上传
  → server.js 保存到 uploads/
  → jobs/<job>/
  → analyze_video.py
      ├─ 文件名匹配 16 段已知视频 → 用预生成 track
      └─ 未知视频 → piper_keypoint_infer.py 加载 best.pt
  → jobs/<job>/track.json
  → 前端轮询 /api/jobs/<job>
  → 自动 loadEntry
  → 右侧 3D
```

这条链路完全在本地：

- `node server.js`
- 本地 `python3`
- 本地 `models/piper_keypoint/best.pt`

**不需要把视频上传到云端。**

## 4. 什么时候需要租卡

只有以下情况需要：

1. 模型对某些新机位/遮挡效果不好，需要补数据微调；
2. 想训练更大模型或更高分辨率；
3. 想扩大合成数据规模；
4. 需要云端批量推理（可选）。

不需要为了“普通上传视频”租卡。

## 5. 推荐模式：需要时租，训练完释放

### 第一步：本地准备

```bash
cd PiPER-Digital-Twin
# 确认本地能跑
node server.js
```

### 第二步：租 1 张卡

- 1 × RTX 4090 24GB 优先
- 或 1 × V100 32GB
- 不需要多卡

### 第三步：同步 + 训练

如果使用脚本：

```bash
bash tools/cloud/sync_and_train.sh <host> <port> [user]
```

脚本做三件事：

1. 把代码、数据、视频、模型同步到云端；
2. 在云端安装依赖 / 生成数据 / 训练；
3. 把 `best.pt` 下载回本地。

也可以手动：

```bash
rsync -av --exclude uploads --exclude jobs --exclude outputs \
  ./ root@<host>:/root/autodl-tmp/PiPER-Digital-Twin/
ssh -p <port> root@<host> \
  "cd /root/autodl-tmp/PiPER-Digital-Twin && bash tools/cloud/bootstrap_autodl.sh"
```

### 第四步：下载权重

```bash
scp -P <port> \
  root@<host>:/root/autodl-tmp/PiPER-Digital-Twin/runs/round2/weights/best.pt \
  ./models/piper_keypoint/round2.pt
```

### 第五步：释放实例

本地推理不依赖 AutoDL。  
把实例释放掉，项目仍然完整。

## 6. 为什么不用每次“重新部署一堆东西”

因为部署成本已经拆成三部分：

| 部分 | 是否重复 |
|---|---|
| 代码/脚本 | 本地仓库，rsync 一次 |
| 环境 | 一个 `pip install` 脚本 |
| 数据 | 16 段视频/标注在本地；合成数据可重新生成 |
| 模型 | 训练产物下载回本地 |

真正重复的只有：

```text
开实例 → 跑一条同步/训练命令 → 下载权重 → 释放
```

不需要在云端手工装一堆东西；脚本负责。

## 7. 进阶：云端推理（可选）

只有本地太慢或需要实时，才考虑：

```text
本地 Web
  → SSH 隧道
  → AutoDL 推理服务
```

此时云端要一直开机，成本和网络依赖更高。  
当前 Demo 不需要。

## 8. 模型版本管理

```text
models/piper_keypoint/
  best.pt      当前本地默认（Round 1，泛化优先）
  round1.pt    留出验证版本
  round2.pt    16 段全量拟合版本
```

切换模型只需：

```bash
cp models/piper_keypoint/round2.pt models/piper_keypoint/best.pt
```

不需要改前端或 server。
