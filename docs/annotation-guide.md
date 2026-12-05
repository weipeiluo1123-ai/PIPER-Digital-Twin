# 16 段视频首帧标注指南

目标：一次性给 16 段 PiPER 视频各标 6 个关节点，用于生成 16 条 track；
不是每次运行都要标。

## 1. 打开页面

确保本地服务器在运行：

```bash
cd PiPER-Digital-Twin
node server.js
```

浏览器打开：

```text
http://localhost:8766/annotate_batch.html
```

## 2. 选择 16 个视频

点击 **“选择视频（可多选）”**，进入：

```text
datasets/piper_videos/
```

按住 `Cmd`/`Ctrl` 全选 16 个 mp4，点击打开。

页面会按文件名排序，显示 `当前 / 总数`。

## 3. 每段视频点 6 个点

按固定顺序点击关节中心：

| 顺序 | 名称 | 位置 |
|---|---|---|
| 1 | base | 底座转轴中心 |
| 2 | shoulder | 大臂根部关节中心 |
| 3 | elbow | 大臂/小臂中间关节中心 |
| 4 | wrist | 腕部关节中心 |
| 5 | tool | 夹爪根部/法兰中心 |
| 6 | tip | 两指夹爪尖端中点 |

注意：

- 点关节中心，不要点框的角；
- 只点前 6 个点，第 7 个点不会记录；
- 点错用“撤销点”；
- 点满 6 个后，“保存并下一段”才可用。

## 4. 保存并继续

每段点完：

1. 点 **“保存并下一段”**；
2. 页面记录到浏览器本地 `localStorage`；
3. 自动进入下一段。

如果中途刷新页面，重新选同一批文件，已保存的点会按文件名恢复。

## 5. 提交

16 段都完成后，点 **“提交全部”**。

页面会调用：

```text
POST /api/seeds/batch
```

保存到：

```text
annotations/batch-seeds.json
```

状态栏显示：

```text
已提交 16 段 → /annotations/batch-seeds.json
```

如果提交失败，点 **“下载 JSON”**，把 `piper-batch-seeds.json` 放到项目目录并告诉我路径。

## 6. 我接下来做什么

拿到 16 段 seed 后：

1. 对每段运行 `track_joints.py`；
2. 生成 16 条 `track_*.json`；
3. 生成 16 个 720p 浏览器视频；
4. 注册到 `data/library.json`；
5. 16 段都能在 Web 下拉框里切换；
6. 再用这些标签继续训练/微调模型。

## 7. 参考图

`docs/annotation_points.jpg` 是 `单右4` 的 6 点示例，只用于确认顺序和大致位置；
不同机位/姿态要按实际关节中心点。
