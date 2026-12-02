# BM Video Download

**简体中文** | [English](./README.en.md)

> 支持 **YouTube、Instagram、X (Twitter)、TikTok、Facebook** 的多平台无水印视频本地提取与下载工具（原名 VideoSnap）。

![BM Video Download 界面预览](./assets/preview.jpg)

---

## 核心特性

- **本地开箱即用**：免密直接解析下载，无每日次数限制，打开即用。
- **桌面级托盘体验**：内置 `launcher.py` 系统托盘启动器与 Edge 独立应用窗口模式，托盘常驻图标支持快速打开或一键退出清理后台服务。
- **多平台解析支持**：集成 `yt-dlp`、`gallery-dl`、`instaloader`、`curl-cffi`、`Playwright` 与内置 `ig_node_module`（Node.js）提取模块，覆盖 YouTube、Instagram、X、TikTok、Facebook 主流视频链接。
- **直链下载与音画自动合并**：支持直链下载与多清晰度选择；针对高画质音视频分离流，内置 `static-ffmpeg` 在本地自动完成混流合并并清理临时文件（最高支持 2GB 单文件）。
- **本地 Cookies 支持**：支持在项目根目录放置 Netscape 格式的 `cookies.txt`，方便解析需要登录态的内容。

---

## 技术栈

- **后端服务**：Python `>= 3.14`、FastAPI、Uvicorn
- **包与环境管理**：`uv`
- **视频解析与混流**：`yt-dlp`、`gallery-dl`、`instaloader`、`curl-cffi`、`playwright`、`static-ffmpeg`、`ig_node_module`（Node.js）
- **桌面托盘集成**：`pystray`、`Pillow`
- **前端界面**：原生 HTML / CSS / JavaScript + PWA

---

## 本地运行指南

### 1. 环境准备

- **Python**：`>= 3.14`（推荐使用 [`uv`](https://docs.astral.sh/uv/) 自动管理 Python 版本与虚拟环境）
- **Node.js & npm**：用于运行 Instagram 提取模块 `ig_node_module`

### 2. 克隆仓库并安装依赖

```bash
git clone https://github.com/GaryLee1314/Video-Download.git
cd Video-Download

# 同步 Python 依赖
uv sync

# 安装 Node.js 解析模块依赖
cd ig_node_module
npm install
cd ..
```

### 3. 启动本地应用

#### 方式一：桌面托盘模式启动（Windows 推荐）

```powershell
# 命令行直接拉起系统托盘与独立应用窗口
uv run python launcher.py
```

也可以直接双击根目录的 **`launcher.vbs`** 静默启动（无控制台黑框），或运行 **`创建桌面快捷方式.bat`** 在桌面生成带图标的应用快捷方式。

#### 方式二：批处理一键启动

双击根目录的 **`launch.bat`**，自动启动本地 `127.0.0.1:8001` 服务并用浏览器应用窗口打开。

#### 方式三：命令行开发模式

```bash
uv run uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

启动后在浏览器访问：

```text
http://127.0.0.1:8001
```

---

## 本地可选配置

### 使用 Cookies（可选）

**默认无需 Cookies**：YouTube、Instagram、X、TikTok、Facebook 五大平台的公开视频均支持免 Cookie 直接解析与下载。仅在目标视频本身需要登录（私密、仅好友、年龄限制）或 YouTube 对当前网络出口触发机器人检测时，才需使用浏览器插件导出 Netscape 格式的 `cookies.txt` 并放置于项目根目录（该文件已被 `.gitignore` 忽略，仅在本地读取）。

### 环境变量

无需改动源码，启动前按需通过环境变量微调：

| 变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `MAX_DOWNLOAD_BYTES` | `2147483648` | 单次允许下载的最大文件体积（字节，默认 2 GB） |
| `MERGE_CONCURRENCY` | `4` | 本地音视频合并最大并发任务数 |
| `MERGE_TIMEOUT_SECONDS` | `300` | 单次本地合并任务超时时间（秒） |
| `COBALT_API_URL` | 未设置（跳过） | 可选的自建 Cobalt 实例地址（支持逗号分隔多个）；未配置则跳过该兜底 |
| `COBALT_API_KEY` | 未设置 | 可选的自建 Cobalt 鉴权密钥（随 `Authorization: Api-Key` 发送） |
| `LOG_LEVEL` | `WARNING` | 日志输出级别 |

---

## 给 AI Agent 的使用声明与接入指南

本项目可作为本地媒体工具链直接供各类 **AI Agent**（如 **Claude Code、OpenAI Codex、Manus、Muse、Cursor、OpenClaw** 等）调用，以实现多平台无水印视频的自动化解析与本地下载。

### 推荐调用流程

#### 1. 通过本地 HTTP API 调用（通用推荐）

Agent 在本地拉起服务（`uv run uvicorn main:app --host 127.0.0.1 --port 8001`）后，按以下两步即可完成下载：

1. **提取视频元信息与格式列表**

   ```http
   POST http://127.0.0.1:8001/api/extract
   Content-Type: application/json

   {
     "url": "https://www.youtube.com/watch?v=..."
   }
   ```

   返回 JSON 中的 `formats` 数组包含各清晰度的 `url`、`ext`、`format_id`、`needs_merge` 以及可选的 `audio_url`。

2. **下载视频到本地文件**

   - 当 `needs_merge` 为 `false` 时（直链下载）：

     ```bash
     curl -L "http://127.0.0.1:8001/api/download?url=<URL编码后的fmt.url>&ext=mp4" -o output.mp4
     ```

   - 当 `needs_merge` 为 `true` 时（自动本地混流合并）：

     ```bash
     curl -L "http://127.0.0.1:8001/api/download_merged?url=<原链接>&format_id=<fmt.format_id>&video_url=<fmt.url>&audio_url=<fmt.audio_url>" -o output.mp4
     ```

#### 2. 直接在 Python 中复用提取模块

Agent 也可在项目目录下通过 `uv run python` 直接调用核心解析函数：

```python
from downloader import extract_video_info

# platform 可选值: "youtube" | "instagram" | "facebook" | "tiktok" | "twitter"
info = extract_video_info("https://x.com/...", "twitter")
```

> **提示**：你也可以直接向 AI Agent 下达自然语言指令，例如：*“基于本地 `Video-Download` 项目启动服务或调用其 API，帮我把这条视频链接无水印下载到当前目录。”*

---

## 免责声明

本项目仅供个人学习、技术研究与本地测试使用。请严格遵守各内容平台的服务条款及所在地法律法规，勿用于任何侵犯版权或未授权分发用途。
