# 验证报告

日期：2026-12-04  
项目：`PiPER Digital Twin`

## 1. 静态验证

命令：

```bash
cd PiPER-Digital-Twin
python3 tools/validate_project.py
```

结果：`ok: true`，**5383 项检查通过**，`outputs/validation.json`。

覆盖 **16 个输入**：

| 组 | 视频 | 分辨率 |
|---|---|---|
| 单右 1/2/3/4/5/6 | `datasets/piper_videos/piper_right*.mp4` + `piper_view.mp4` | 720×736 / 720×1280 |
| 单左 1/2/3/4/5/6 | `datasets/piper_videos/piper_left*.mp4` | 720×672 / 720×1280 |
| 单前 1/2 | `datasets/piper_videos/piper_front*.mp4` | 720×1280 |
| 单后 1/2 | `datasets/piper_videos/piper_rear*.mp4` | 720×1280 |

检查项包括：

- 视频 30 fps、帧数、分辨率、首帧非黑；
- 轨迹时间单调、6 个 q、所有框在画面内；
- `data/library.json` 包含 16 个输入条目；
- URDF 13 个 link、6 个 revolute joint、轴/限位存在；
- 11 个 DAE/STL 引用全部存在；
- Three.js、ColladaLoader、OrbitControls、TGALoader、app.js、
  piper-model.js、annotate.js、annotate.html、view3d.html、server.js、
  tools/analyze_video.py、tools/test_upload_api.py、docs/analyzer.md 均存在。

## 2. 浏览器冒烟验证

命令（需要项目服务器已在 8766 运行，且本机有 Chrome）：

```bash
node tools/smoke_browser.mjs
```

结果：`ok: true`，**19/19 通过**，`outputs/browser_validation.json`。

| 检查 | 结果 |
|---|---|
| 官方 PiPER 模型加载 | 通过 |
| 视频 readyState ≥ 3 | 通过 |
| muted 自动播放未暂停 | 通过 |
| 视频时间前进或循环 | 通过 |
| 关节框 canvas 有尺寸 | 通过 |
| q 包含 J1–J6 | 通过 |
| q 随时间变化 | 通过 |
| 无运行时异常 | 通过 |
| 同步视角默认开启 | 通过 |
| 状态文字在左上角 | 通过 |
| 切换到 `left3` 预设 | 通过 |
| `left3` 视频尺寸 720×672 | 通过 |
| `left3` q 包含 J1–J6 | 通过 |
| `left3` 自动播放 | 通过 |
| 切换后无运行时异常 | 通过 |
| 上传视频并自动解析 | 通过 |
| 上传后自动加载视频 | 通过 |
| 上传条目出现在下拉框 | 通过 |
| 16 条 library entry 全部加载 | 通过 |

截图：

- `docs/browser_smoke.png`：`side4` 自动播放；
- `docs/preset_left3.png`：切换到 `left3`；
- `docs/upload_clean.png`：上传新视频后自动加载，且不加入默认下拉列表；
- `docs/upload_left_model.png`：左侧未知视频自动匹配 left 视角 q0/camera；
- `docs/library_16.png`：16 段全部注册后的页面；
- `docs/all16_right5.png`、`docs/all16_front1.png`：新增单右5 / 单前1 的联合调试截图；
- `docs/preview_full.png`：完整页面；
- `docs/side_by_side.mp4`：左真实视频 / 右 3D 同步对比（约 4.5s）；
- `docs/motion_compare.png`：0.5 s / 2.6 s 两个时刻对比。

## 3. 上传 API 验证

命令（需要服务器已启动）：

```bash
python3 tools/test_upload_api.py
```

结果：`ok: true`，`outputs/upload_validation.json`。

| 场景 | 结果 |
|---|---|
| 上传已知 `piper_view.mp4` | `ready`，返回预生成 track |
| 上传未知 `unknown.mp4` | `ready`，走 `piper_keypoint` 本地模型推理 |
| 模型不存在时上传未知视频 | `needs_model`，明确提示需要检测模型 |

浏览器上传测试由 `tools/smoke_browser.mjs` 覆盖：通过 `#uploadVideo` 选择
`datasets/piper_videos/piper_view.mp4`，轮询 job，自动加载但不加入默认下拉，`docs/upload_clean.png`。

## 4. 视觉验证

- 视频、关节框、曲线和 3D 模型共用一条时间轴；
- 3D 关节处有青色标记，夹爪末端有黄色探针；
- 夹爪末端轨迹线显示运动路径；
- “同步增强”滑块默认 1.35×，可放大虚拟运动幅度；
- 每个预设带独立相机视角；“同步视角”勾选时锁定 3D 相机；
- 顶部“视频”下拉可在 `side4` / `left3` 之间切换，视频、轨迹、模型同步重绑。

## 5. 没有验证的部分

- 关节角绝对精度：没有编码器/标定真值；
- 2D 框的检测精度：没有人工标注的逐帧框真值；
- 遮挡/快速运动/换机位：主要验证 `side4`、`left3`；`front/rear` 存在单目方向歧义，
  仍可能出现“真实上抬、虚拟下压”的问题；
- 多视角融合：现有视频不是同步采集；
- 实时检测：当前是离线 KLT 轨迹，不是浏览器实时检测；
- 任意新视频：上传链路已通；有 `models/piper_keypoint/best.pt` 时走模型推理，
  没有模型时返回 `needs_model`。当前模型是 Demo 精度，不保证新机位/遮挡。

## 6. 结论

当前 Demo 的验收结论是：

> **视频时间轴、关节框、关节曲线、官方 PiPER URDF 模型、3D 渲染、16 段视频切换、
> Web 上传 → job → 自动加载链路已经跑通。**

已知 16 段走预生成 track；未知视频走 `models/piper_keypoint/best.pt` 模型。
但模型是视觉 2D 关键点，不是标定后的关节角；不能声称“已实现标定后的关节角数字孪生”。
下一步应接入编码器或相机标定 + IK，再用 MAE/重投影误差做真正的精度验收。
