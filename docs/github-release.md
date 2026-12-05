# 上传 GitHub 前的整理清单

## 1. 建议提交的内容

```text
代码：
  index.html / view3d.html / annotate*.html
  js/ css/ server.js package.json
  tools/ training/ configs/
  docs/
  data/library.json
  data/track_*.json
  annotations/batch-seeds.json
  models/piper/（URDF/DAE/STL，注意许可）
  vendor/
```

演示数据：

```text
datasets/piper_videos/*.mp4   （约 26MB，16 段 720p）
models/piper_keypoint/best.pt （约 5.4MB）
models/piper_keypoint/round1.pt / round2.pt（可选）
```

## 2. 不建议提交的内容

```text
uploads/         运行时上传
jobs/            运行时任务
runs/            云端训练日志/checkpoint
outputs/track_*/ 可从 CSV 重建
*.pyc / __pycache__/
.env / SSH key / 密码 / token
原始 4K 视频（666MB）
```

`.gitignore` 已覆盖运行时目录和缓存。

## 3. 大文件策略

仓库当前主要体积：

| 内容 | 约 |
|---|---:|
| 16 段 720p 视频 | 26 MB |
| PiPER URDF/网格 | 7 MB |
| 关键点权重 | 16 MB（3 个） |
| 文档截图 | 11 MB |
| 代码/数据/其他 | 25 MB |

如果 GitHub 单仓库超限：

1. 把 `datasets/piper_videos/` 放到 Git LFS；
2. 或只保留 `piper_view.mp4` / `piper_left3.mp4` 作为示例；
3. 或把数据集放 HuggingFace/Dropbox，README 提供下载；
4. 权重可放 Releases 或 Git LFS。

## 4. 敏感信息检查

- 不要把 AutoDL 密码、SSH 私钥、API token 写进仓库；
- 不要提交 `~/.ssh`、`*.pem`、`*.key`；
- 不要提交云端 `runs/` 中的路径/主机信息；
- 视频里的人脸、屏幕、工牌需要打码或替换；
- 如果数据来自客户现场，先确认授权。

建议执行：

```bash
grep -RIn "password\|passwd\|token\|secret\|ssh-" \
  --exclude-dir=.git --exclude-dir=uploads --exclude-dir=jobs .
```

## 5. 复现步骤

```bash
git clone https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin.git PiPER-Digital-Twin
cd PiPER-Digital-Twin
node server.js
# http://localhost:8766/
```

需要模型推理的话，确认 `models/piper_keypoint/best.pt` 存在；  
需要重新训练的话，按 [local-cloud.md](local-cloud.md) 租卡并运行 `tools/cloud/sync_and_train.sh`。

## 6. 数据与权重声明

建议在 README 加一段：

> 16 段演示视频来自本人实验环境，仅用于方法展示；  
> PiPER URDF/网格来自 AgileX 官方仓库，遵循其许可；  
> 关键点权重由本人用合成数据 + 本数据集微调，未使用第三方私有数据。
