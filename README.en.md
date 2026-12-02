# BM Video Download

[简体中文](./README.md) | **English**

> A local multi-platform watermark-free video extraction and download tool for **YouTube, Instagram, X (Twitter), TikTok, and Facebook** (formerly VideoSnap).

![BM Video Download Preview](./assets/preview.jpg)

---

## Key Features

- **Ready Out of the Box Locally**: No access code or daily download quota required—launch and download immediately.
- **Desktop System Tray Experience**: Built-in `launcher.py` system tray manager and Edge standalone app window mode, with quick reopen and clean background shutdown on exit.
- **Multi-Platform Extraction**: Combines `yt-dlp`, `gallery-dl`, `instaloader`, `curl-cffi`, `Playwright`, and the bundled `ig_node_module` (Node.js) extractor to cover YouTube, Instagram, X, TikTok, and Facebook links.
- **Direct & Auto-Merged Downloads**: Supports direct media URLs as well as automatic local muxing of high-definition video/audio streams via `static-ffmpeg`, cleaning up temporary files automatically (up to 2 GB per file).
- **Local Cookies Support**: Supports placing a Netscape-format `cookies.txt` in the project root for authenticated media extraction.

---

## Tech Stack

- **Backend**: Python `>= 3.14`, FastAPI, Uvicorn
- **Package & Environment Management**: `uv`
- **Extraction & Media Processing**: `yt-dlp`, `gallery-dl`, `instaloader`, `curl-cffi`, `playwright`, `static-ffmpeg`, `ig_node_module` (Node.js)
- **Desktop Tray Integration**: `pystray`, `Pillow`
- **Frontend**: Vanilla HTML / CSS / JavaScript + PWA

---

## Local Setup & Usage

### 1. Prerequisites

- **Python**: `>= 3.14` (recommended to let [`uv`](https://docs.astral.sh/uv/) manage the Python runtime and virtual environment automatically)
- **Node.js & npm**: Required for the Instagram extraction module `ig_node_module`

### 2. Clone & Install Dependencies

```bash
git clone https://github.com/GaryLee1314/Video-Download.git
cd Video-Download

# Sync Python dependencies
uv sync

# Install Node.js extractor dependencies
cd ig_node_module
npm install
cd ..
```

### 3. Launch Locally

#### Option 1: Desktop System Tray Mode (Recommended on Windows)

```powershell
# Launch the tray manager and standalone app window
uv run python launcher.py
```

You can also double-click **`launcher.vbs`** in the project root for silent startup (no console window), or run **`创建桌面快捷方式.bat`** to generate a desktop shortcut with the app icon.

#### Option 2: Batch Script

Double-click **`launch.bat`** in the project root to start the local `127.0.0.1:8001` backend and open the app window.

#### Option 3: CLI Development Mode

```bash
uv run uvicorn main:app --host 127.0.0.1 --port 8001 --reload
```

Then open in your browser:

```text
http://127.0.0.1:8001
```

---

## Optional Local Configuration

### Using Cookies (Optional)

**No Cookies Required by Default**: Public videos across all five supported platforms (YouTube, Instagram, X, TikTok, and Facebook) can be extracted and downloaded without cookies. A Netscape-format `cookies.txt` in the project root is only needed when a target video requires authentication (private, friends-only, or age-restricted content) or when YouTube triggers a bot verification challenge on your current network exit IP (this file is ignored by `.gitignore` and read locally only).

### Environment Variables

Adjust runtime behavior via environment variables before launching without modifying source files:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `MAX_DOWNLOAD_BYTES` | `2147483648` | Maximum allowed file size per download in bytes (default: 2 GB) |
| `MERGE_CONCURRENCY` | `4` | Maximum concurrent local video/audio merge tasks |
| `MERGE_TIMEOUT_SECONDS` | `300` | Timeout in seconds for each local merge task |
| `COBALT_API_URL` | Unset (skipped) | Optional self-hosted Cobalt instance URL(s) (comma-separated); skipped if unset |
| `COBALT_API_KEY` | Unset | Optional API key for self-hosted Cobalt (`Authorization: Api-Key`) |
| `LOG_LEVEL` | `WARNING` | Application logging level |

---

## For AI Agents (Usage & Integration)

This repository is designed to serve as a local media utility for **AI Agents** (such as **Claude Code, OpenAI Codex, Manus, Muse, Cursor, OpenClaw**, etc.), enabling automated watermark-free video extraction and downloading across supported platforms.

### Recommended Integration Workflow

#### 1. Call via Local HTTP API (Recommended)

After starting the local server (`uv run uvicorn main:app --host 127.0.0.1 --port 8001`), an agent can complete a download in two steps:

1. **Extract video metadata & available formats**

   ```http
   POST http://127.0.0.1:8001/api/extract
   Content-Type: application/json

   {
     "url": "https://www.youtube.com/watch?v=..."
   }
   ```

   The returned `formats` array includes `url`, `ext`, `format_id`, `needs_merge`, and optional `audio_url` for each quality option.

2. **Download the video file locally**

   - If `needs_merge` is `false` (direct stream):

     ```bash
     curl -L "http://127.0.0.1:8001/api/download?url=<url_encoded_fmt_url>&ext=mp4" -o output.mp4
     ```

   - If `needs_merge` is `true` (local FFmpeg muxing):

     ```bash
     curl -L "http://127.0.0.1:8001/api/download_merged?url=<orig_url>&format_id=<fmt.format_id>&video_url=<fmt.url>&audio_url=<fmt.audio_url>" -o output.mp4
     ```

#### 2. Import the Python Extractor Directly

Agents can also invoke the core extractor directly via `uv run python`:

```python
from downloader import extract_video_info

# platform options: "youtube" | "instagram" | "facebook" | "tiktok" | "twitter"
info = extract_video_info("https://x.com/...", "twitter")
```

> **Tip**: You can instruct an AI Agent directly in natural language, e.g., *"Use the local `Video-Download` project to start its service or call its API, and download this video URL without watermark to my desktop."*

---

## Disclaimer

This project is intended solely for personal learning, technical research, and local testing. Please comply with the terms of service of target platforms and applicable local laws, and do not use it for copyright infringement or unauthorized redistribution.
