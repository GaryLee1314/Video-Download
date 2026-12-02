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

### Using Cookies

If certain links require an authenticated session, export a Netscape-format `cookies.txt` via a browser extension and place it in the project root (ignored by `.gitignore`, read locally only).

### Environment Variables

Adjust runtime behavior via environment variables before launching without modifying source files:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `MAX_DOWNLOAD_BYTES` | `2147483648` | Maximum allowed file size per download in bytes (default: 2 GB) |
| `MERGE_CONCURRENCY` | `4` | Maximum concurrent local video/audio merge tasks |
| `MERGE_TIMEOUT_SECONDS` | `300` | Timeout in seconds for each local merge task |
| `LOG_LEVEL` | `WARNING` | Application logging level |

---

## Disclaimer

This project is intended solely for personal learning, technical research, and local testing. Please comply with the terms of service of target platforms and applicable local laws, and do not use it for copyright infringement or unauthorized redistribution.
