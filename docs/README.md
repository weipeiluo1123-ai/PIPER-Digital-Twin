# PiPER-Digital-Twin 文档索引

## 先看

- [Windows 复现](windows.md) — Windows 环境、Python/Chrome 路径、上传测试

1. [README](../README.md) — 项目简介、启动、功能
2. [项目结构](project-structure.md) — 目录、模块职责、数据流
3. [本地 / 云端分工](local-cloud.md) — 新视频在哪处理、什么时候需要 GPU

## 运行与输入

- [六个关节与 6 个跟踪点](joints.md) — J1–J6、局部轴、base/shoulder 重合
- [新视频端到端处理流程](pipeline.md) — 上传、job、.pt、track、3D、文件作用

- [分析器接口](analyzer.md) — 上传、job、result/track contract
- [视频输入指南](annotation-guide.md) — 16 段首帧批量标注
- [为什么标 16×6 个点](annotation-why.md) — 标注的用途
- [实现原理](method.md) — 视觉代理、KLT、q 映射
- [技术架构](architecture.md) — 模块、时间模型、坐标、失败处理

## 发布与跨平台

- [建仓库与跨平台复现](git-setup.md) — git init、LFS、Windows 命令
- [Windows 复现](windows.md) — Python/Chrome 路径

## 路线图

- [短板与下一步](roadmap.md) — 优先级、验收标准、不建议做的事

## 项目审计

- [梳理与修正记录](audit.md) — 结构问题、已改项、剩余边界

## 数据与发布

- [数据集说明](../datasets/README.md) — 16 段 720p 视频、独立存放
- [GitHub 发布清单](github-release.md) — 提交/忽略/大文件/敏感信息

## 训练

- [本地模型训练说明](model-training.md) — 合成/真实数据、标签、网络、两轮训练、复现命令

- [现成模型调研](pretrained-survey.md) — RoboPose/HoRoPose/人体姿态评测
- [模型微调记录](training-rounds.md) — Round 1/2、数据、误差
- [云端训练脚本](local-cloud.md#5-推荐模式需要时租训练完释放) — `tools/cloud/`

## 验证

- [CITATION.cff](../CITATION.cff) — 引用信息
- [.github/workflows/validate.yml](../.github/workflows/validate.yml) — 静态 CI

- [验证报告](validation.md) — 静态 5383 项、浏览器 19/19、上传 API
- [测试脚本](../tools/) — `validate_project.py`、`smoke_browser.mjs`、`test_upload_api.py`

## 图片

- `preview_full.png` — 16 段主页面
- `library_16.png` — 16 段全部注册
- `upload_clean.png` — 新视频模型推理后自动加载，不加入默认列表
- `side_by_side.mp4` / `side_by_side.jpg` — 左真实视频 / 右 3D 同步对比
- `preset_left3.png` — 左侧视角
- `motion_compare.png` — 两个时刻对比
