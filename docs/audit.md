# 项目梳理与问题修正记录

日期：2026-12-05  
项目：`PiPER-Digital-Twin`

## 1. 已修正的结构问题

| 问题 | 处理 |
|---|---|
| 项目名 `Robot_Angle_Twin` 含义不够明确 | 重命名为 `PiPER-Digital-Twin` |
| `Projects/` 下有失败项目与空目录 | 删除 `cache/`、`codex-plugin-repo/`、`Robot-Digital-Twin/` |
| 16 段视频放在顶层 `videos/` | 移到 `datasets/piper_videos/`，作为独立数据集 |
| `library.json` 仍指向旧 `videos/` | 16 个 entry 全部改为 `datasets/piper_videos/` |
| 上传结果不断追加到下拉框 | 改为只显示“当前上传结果”，不加入默认 16 段 |
| 上传历史只存在内存 | `jobs/index.ndjson` 记录每次 job |
| 已知视频匹配使用子串，`new_right5` 会误匹配 | 改为“文件名完全相等”或“以 -<entry 文件名> 结尾” |
| `make_demo_video.py` 默认输入输出同一路径 | 默认输出改为 `piper_view_web.mp4`，并禁止 source==output |
| `project-structure.md` 有两个 `## 4` | 重新编号 |
| 旧调试图、旧脚本残留 | 删除 `front_sign_*`、`front1_current`、`add_real_labels.py` 等 |
| UI 把跟踪点叫 J1–J6 | 改为 **P1–P6**；真实关节角仍为 **J1–J6** |
| 3D 里只看到 5 个青色点 | 补 `base_link` 标记；J1/J2、J4/J5 原点重合是 URDF 结构 |
| 黄色末端点悬空 | 从 `gripper_base +Z` 改挂到 `gripper_link1` 指尖 |

## 2. 已补充的技术说明

- `docs/pipeline.md`：上传 → job → `.pt` → `track.json` → 3D 全流程与文件作用
- `docs/joints.md`：J1–J6、局部轴、P1–P6 与关节的区别
- `docs/local-cloud.md`：本地推理与云端训练分工
- `docs/annotation-why.md`：16×6 标注的用途
- `docs/github-release.md`：GitHub 发布前检查清单
- `datasets/README.md`：数据集独立存放说明

## 3. 仍需明确的技术边界

1. **当前是 2D 视觉代理，不是编码器级关节角**；
2. J1 base yaw 在单目 2D 中没有可靠观测，当前 q1 近似固定；
3. 前/后视角有单目深度和方向歧义，仍可能“真实上抬、虚拟下压”；
4. 新视频只在同类型、单臂可见、机位接近训练分布时较稳；
5. 工程级精度需要相机标定 + PnP/IK，或多视角/编码器；
6. 原始 4K 视频已随 `Robot-Digital-Twin` 删除，当前只保留 16 段 720p；
7. AutoDL 密码曾在对话中出现，发布前应重置或销毁旧实例。

## 4. 验证

- 静态：**5383 项通过**
- 浏览器：**19/19 通过**
- 16 段：全部加载
- 新视频：本地 `.pt` 推理 → 自动加载
- 上传结果：不进入默认下拉

报告见 `docs/validation.md`。
