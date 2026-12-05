# 实现原理与边界

相关文档：

- [架构说明](architecture.md)
- [验证报告](validation.md)


## 1. 参考 camera3Dlive 的部分

- 单一视频主时钟；
- 视频上叠加目标框；
- 离线轨迹兜底；
- 视频 / 目标框 / 3D 模型 / 曲线共用时间轴；
- 状态栏显示当前时间和检测信息。

## 2. 和 camera3Dlive 的关键差异

camera3Dlive 识别的是**水瓶/充电宝**，用固定桌面平面把 2D 相对位移映射到 X/Z，
再用 `minAreaRect` 得到绕 Y 的旋转。它没有关节角、没有 URDF、没有相机标定。

本项目识别的是**PiPER 的 6 个关节/连杆点**，驱动的是**官方 URDF** 的 6 个转动关节。
但当前仍然是视觉代理：

```text
2D 关节框中心
  → 相邻点连线方向
  → 相对投影角
  → 手工偏移/符号
  → PiPER 关节角
```

因为没有相机内参、外参和 3D 三角化，`q` 不是标定后的物理关节角。

## 3. 跟踪

`tools/track_joints.py`：

1. 读取 `configs/piper_sideview_6.json` 的 6 个首帧点；
2. 在每个点周围提取角点；
3. 用金字塔 LK 做前向-后向光流，剔除不一致点；
4. 用背景特征估计 affine，累计到首帧，得到稳定坐标；
5. 每 4 帧输出一个样本：原始像素坐标、稳定坐标、跟踪状态；
6. `tools/build_web_data.py` 把稳定点转成相对投影角，把原始点转成框坐标。

## 4. 2D 到 3D 的映射

- 图像 y 向下，角度计算时取反；
- 相对角 `q2..q6` 由相邻连杆方向差得到；
- PiPER 的初始姿态 `Q0` 和符号是手工选的，让首帧的 3D 轮廓接近视频；
- 之后只叠加相对角变化，因此模型会跟随同一运动趋势，但不是精确姿态。

这也是为什么页面标注 `VISUAL PROXY / VISUAL ESTIMATE`。

## 4.1 上传 / job 流程

页面顶部“上传视频分析”是主入口：

```text
POST /api/upload
  → jobs/<id>/result.json + track.json
  → /api/jobs/<id>
  → 前端自动 loadEntry()
```

当前 `tools/analyze_video.py` 先匹配 16 段已验证视频名；未知视频再走本地关键点模型。
未知视频返回 `needs_model`；把该分支替换为 PiPER 关键点模型即可实现任意视频自动解析，
前端和 server 不需要改。接口见 [analyzer.md](analyzer.md)。

## 4.2 多视频预设

`data/library.json` 汇总 16 个输入条目；页面顶部下拉动态生成：

- 切换时 `loadEntry()` fetch 对应 track JSON，重新设置 `video.src`、`track`、`q0`；
- `loadedmetadata` 后回到 0 秒并自动播放；
- 关节框、曲线、3D 模型和轨迹 trail 一起重绑；
- 新增视频只需注册 library entry，不改前端。

当前 16 个输入都来自同一批单关节视频，但机位不同；q0 只是视觉对齐，
不代表与 `side4` 共享同一相机。

## 5. 3D 模型

`js/piper-model.js`：

- 从 `models/piper/piper_with_gripper.urdf` 读取 link/joint；
- 将 URDF 的 Z-up 转到 Three.js 的 Y-up；
- 每个 joint 建 origin frame + rotator；
- DAE 网格用 `ColladaLoader` 加载；
- 关节角写入 `rotator.quaternion.setFromAxisAngle(axis, q)`；
- 固定关节和夹爪按 URDF 连接，夹爪不做开合动画。

## 6. 工程化下一步

要达到“关节同步数字孪生”，建议按以下顺序替换：

1. **相机标定**：内参 + 畸变；固定相机时外参一次标定；
2. **2D 关键点**：YOLO-Pose/关键点模型，替代手工种子 + KLT；
3. **多视角三角化**：多相机同步后得到 3D 关节位置；
4. **PiPER IK/因子图**：用 URDF 约束求解 q；
5. **编码器**：PiPER SDK 读关节角，作为主状态源和 MAE 基准；
6. **状态仲裁**：encoder 优先，vision 校验，异常回退；
7. **实时化**：WebSocket 推 q(t)，Three.js/Unity 端只做渲染。

在此之前，当前 Demo 的定位是：**验证视频时间轴、关节框、URDF 模型和曲线已经
能在浏览器里同步运行**，而不是精度验收。
