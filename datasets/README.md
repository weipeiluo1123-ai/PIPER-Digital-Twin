# PiPER 视频数据集

## 目录

```text
datasets/
└── piper_videos/
    ├── piper_view.mp4      单右4（side4）
    ├── piper_left3.mp4     单左3（left3）
    ├── piper_right1..6.mp4 单右 1/2/3/5/6（right4 用 piper_view）
    ├── piper_left1..6.mp4  单左 1/2/4/5/6（left3 单独）
    ├── piper_front1/2.mp4  单前 1/2
    └── piper_rear1/2.mp4   单后 1/2
```

这 16 个文件是用于 Web 演示的 **720p H.264 版本**，不是原始 4K 素材。

## 为什么独立存放

- 代码仓库不绑定具体数据路径；
- `data/library.json` 负责把输入映射到视频和 track；
- 替换/新增数据集时，只改 `library.json` 和 track，不改前端；
- 便于把数据放到 Git LFS、网盘或私有存储。

## 不包含的内容

以下不放在这个目录，也不建议提交到普通 Git：

- 原始 4K 视频（约 666 MB）；
- 合成训练集（可重新生成）；
- `runs/` 训练日志和 checkpoint；
- 运行时的 `uploads/`、`jobs/`。

## 隐私与授权

这些视频来自实验环境，可能包含：

- 桌面、设备、场地；
- 屏幕上的文字；
- 偶尔出现的人。

上传到 GitHub 前请确认：

1. 没有需要打码的人脸/屏幕；
2. 没有客户或未公开的项目信息；
3. 机械臂 URDF/网格的授权符合 AgileX 的许可；
4. 训练权重（`models/piper_keypoint/*.pt`）的再分发权限。

`models/piper/NOTICE.md` 记录了官方 URDF 的来源和许可。

## 替换成自己的数据

1. 把视频放到 `datasets/piper_videos/`；
2. 在 `data/library.json` 增加 entry；
3. 生成对应 `data/track_*.json`；
4. 刷新页面。

详见 [../docs/local-cloud.md](../docs/local-cloud.md) 和 [../docs/annotation-guide.md](../docs/annotation-guide.md)。
