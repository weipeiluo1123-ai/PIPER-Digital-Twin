# Windows 复现指南

## 1. 需要安装

- Git
- Node.js 18+（`node --version`）
- Python 3.10/3.11（`python --version`）
- Google Chrome
- 可选：Visual Studio Code

## 2. 克隆与安装

```powershell
git clone https://github.com/weipeiluo1123-ai/PIPER-Digital-Twin.git PiPER-Digital-Twin
cd PiPER-Digital-Twin
python -m pip install -r requirements.txt
```

如果要用浏览器冒烟测试：

```powershell
node --version   # 建议 Node 22+，测试脚本使用全局 WebSocket
```

## 3. 启动

```powershell
node server.js
```

打开：

```text
http://localhost:8766/
```

Windows 下 `server.js` 会自动使用 `python` 启动分析器。  
如果 Python 不在 PATH，设置：

```powershell
$env:PYTHON_BIN = "C:\Path\To\python.exe"
node server.js
```

## 4. 上传与推理

- 默认 16 段：直接播放预生成 track；
- 新视频：本地 `models/piper_keypoint/best.pt` 推理；
- 首次推理会加载 PyTorch/Ultralytics，可能比 macOS 稍慢。

## 5. Windows 注意事项

1. **路径含中文/空格**：项目已使用 `path`/`Path`，但仍建议放在无空格路径；
2. **Python 命令**：Windows 通常是 `python`，不是 `python3`；
3. **Chrome 路径**：`tools/smoke_browser.mjs` 已自动查找常见安装路径；也可设置 `CHROME_BIN`：

   ```powershell
   $env:CHROME_BIN = "C:\Program Files\Google\Chrome\Application\chrome.exe"
   node tools/smoke_browser.mjs
   ```

4. **GPU 训练**：`requirements-training.txt` 里的 PyBullet/训练依赖建议在 AutoDL/Linux 上装；
5. **视频编码**：浏览器需要 H.264/WebM；当前 16 段是 H.264；
6. **Git 大文件**：视频约 26MB、权重约 16MB；建议 Git LFS，或把 `datasets/` 放 Releases/网盘。

## 6. 验证

```powershell
python tools/validate_project.py

# 需要服务器已启动
python tools/test_upload_api.py
```

浏览器冒烟：

```powershell
$env:CHROME_BIN = "C:\Program Files\Google\Chrome\Application\chrome.exe"
node tools/smoke_browser.mjs
```
