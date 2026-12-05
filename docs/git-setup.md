# 建仓库与跨平台复现

## 1. 结论

**可行。** 当前项目是：

- Node.js 静态服务 + 浏览器前端；
- Python 本地推理（`.pt`）；
- 数据、模型、文档都在项目内；
- 不依赖 macOS 专属库；
- Windows 只需安装 Node、Python、Chrome。

需要特殊处理的只有：

- Python 命令在 Windows 叫 `python`，不是 `python3`；
- Chrome 路径自动探测/可设置 `CHROME_BIN`；
- 视频/权重较大，建议 Git LFS 或分开存放；
- 原始 4K 视频已删除，仓库里只有 720p 演示版。

## 2. 初始化仓库

```bash
cd PiPER-Digital-Twin
git init
git add .
git status --short
```

先检查：

```bash
# 不应该出现 uploads/ jobs/ runs/ 或密钥
git status --short | grep -E "uploads/|jobs/|runs/|\.env|\.pem|\.key" || true
```

提交：

```bash
git commit -m "Initial PiPER digital twin demo"
git branch -M main
git remote add origin https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin.git
git push -u origin main
```

## 3. 大文件策略

当前大致体积：

| 内容 | 约 |
|---|---:|
| 16 段 720p 视频 | 26 MB |
| PiPER URDF/网格 | 7 MB |
| 关键点权重 | 16 MB |
| 文档截图 | 10 MB |
| 代码/数据/其他 | 25 MB |

**直接 push 通常也可以**（单文件都小于 100MB）。

如果仓库以后变大，建议：

```bash
git lfs install
git lfs track "datasets/piper_videos/*.mp4"
git lfs track "models/piper_keypoint/*.pt"
git add .gitattributes
git add .
git commit -m "Track datasets and weights with Git LFS"
```

使用 LFS 后，Windows 协作者也要：

```powershell
git lfs install
git clone https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin.git
```

## 4. Windows 复现

```powershell
git clone https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin.git PiPER-Digital-Twin
cd PiPER-Digital-Twin
python -m pip install -r requirements.txt
node server.js
```

打开：

```text
http://localhost:8766/
```

如果 `python` 不在 PATH：

```powershell
$env:PYTHON_BIN = "C:\Path\To\python.exe"
node server.js
```

Chrome 冒烟测试：

```powershell
$env:CHROME_BIN = "C:\Program Files\Google\Chrome\Application\chrome.exe"
node tools/smoke_browser.mjs
```

详细见 [windows.md](windows.md)。

## 5. 发布前检查

- [ ] `git status` 没有 `uploads/`、`jobs/`、`runs/`；
- [ ] 没有 `.env`、SSH key、密码、token；
- [ ] 视频里的人脸/屏幕/工牌已确认可公开；
- [ ] `models/piper/NOTICE.md` 许可说明保留；
- [ ] README 说明“2D 视觉代理，不是编码器级精度”；
- [ ] 数据集和权重来源/再分发权限确认；
- [ ] 原始 4K 视频不包含在仓库。

## 6. 当前验证

```bash
python3 tools/validate_project.py
node tools/smoke_browser.mjs
python3 tools/test_upload_api.py
```

结果：

- 静态：5383 项通过；
- 浏览器：19/19 通过；
- 上传 API：已知/未知视频均 ready。
