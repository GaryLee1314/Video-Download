# -*- coding: utf-8 -*-
import logging
import mimetypes
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Optional

import httpx
import static_ffmpeg
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.background import BackgroundTasks
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from static_ffmpeg.run import get_or_fetch_platform_executables_else_raise

from downloader import (
    extract_video_info,
    get_active_proxy,
    is_local_port_open,
    strip_ansi,
)

# 注入内置 ffmpeg / ffprobe 可执行路径
static_ffmpeg.add_paths()

app = FastAPI(title="BM Video Download API")
logger = logging.getLogger(__name__)

# 本地运行资源保护配置（默认单文件上限 2GB、最大混流并发 4、单任务超时 300s）
MAX_DOWNLOAD_BYTES = int(os.getenv("MAX_DOWNLOAD_BYTES", str(2048 * 1024 * 1024)))
MERGE_TIMEOUT_SECONDS = int(os.getenv("MERGE_TIMEOUT_SECONDS", "300"))
merge_semaphore = threading.BoundedSemaphore(int(os.getenv("MERGE_CONCURRENCY", "4")))

STATIC_ROOT = Path("static").resolve()
STATIC_ROOT.mkdir(parents=True, exist_ok=True)


def enforce_known_size(headers) -> None:
    """校验响应体大小是否超出本地安全上限"""
    raw_size = headers.get("content-length") or headers.get("Content-Length")
    if not raw_size:
        return
    try:
        size = int(raw_size)
    except ValueError:
        return
    if size > MAX_DOWNLOAD_BYTES:
        limit_mb = MAX_DOWNLOAD_BYTES // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"文件体积超过 {limit_mb} MB 限制。")


@app.get("/static/{file_path:path}")
def serve_static(file_path: str):
    """手动读取静态资源并返回，校验路径边界防止目录穿越"""
    target_path = (STATIC_ROOT / file_path).resolve()
    try:
        target_path.relative_to(STATIC_ROOT)
    except ValueError:
        raise HTTPException(status_code=403, detail="Forbidden")

    if not target_path.is_file():
        raise HTTPException(status_code=404, detail="Static file not found")

    media_type, _ = mimetypes.guess_type(str(target_path))
    return Response(content=target_path.read_bytes(), media_type=media_type or "application/octet-stream")


class ExtractRequest(BaseModel):
    url: str
    platform: Optional[str] = None


@app.get("/")
async def root():
    return FileResponse(str(STATIC_ROOT / "index.html"))


@app.post("/api/extract")
async def extract_video(body: ExtractRequest):
    """根据视频链接识别平台并提取可用清晰度格式列表"""
    if not body.url:
        raise HTTPException(status_code=400, detail="Missing url")

    url_lower = body.url.lower()
    detected_platform = None
    try:
        domain = urllib.parse.urlparse(url_lower).netloc
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid URL format")

    if domain.endswith("youtube.com") or domain.endswith("youtu.be"):
        detected_platform = "youtube"
    elif domain.endswith("instagram.com"):
        detected_platform = "instagram"
    elif domain.endswith("facebook.com") or domain.endswith("fb.watch") or domain.endswith("fb.com"):
        detected_platform = "facebook"
    elif domain.endswith("tiktok.com"):
        detected_platform = "tiktok"
    elif domain.endswith("x.com") or domain.endswith("twitter.com"):
        detected_platform = "twitter"

    if not detected_platform:
        raise HTTPException(
            status_code=400,
            detail="Unsupported URL. Only YouTube, Instagram, Facebook, TikTok, and X (Twitter) are supported.",
        )

    result = extract_video_info(body.url, detected_platform)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Unknown error extracting video"))

    return result


@app.get("/api/download")
async def download_video(url: str, ext: str = "mp4"):
    """流式代理下载媒体直链，并注入对应平台的防盗链请求头"""
    if not url:
        raise HTTPException(status_code=400, detail="Missing url")

    proxy_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "identity;q=1, *;q=0",
    }

    url_lower = url.lower()
    if "tiktok" in url_lower or "tiktokcdn" in url_lower:
        proxy_headers["Referer"] = "https://www.tiktok.com/"
        proxy_headers["Cookie"] = "tt_csrf_token=none; tt_webid=1"
    elif "tikwm" in url_lower:
        proxy_headers["Referer"] = "https://www.tikwm.com/"
    elif "instagram" in url_lower or "cdninstagram" in url_lower:
        proxy_headers["Referer"] = "https://www.instagram.com/"
    elif "facebook" in url_lower or "fbcdn" in url_lower:
        proxy_headers["Referer"] = "https://www.facebook.com/"
    elif "youtube" in url_lower or "googlevideo" in url_lower:
        proxy_headers["Referer"] = "https://www.youtube.com/"

    active_proxy = get_active_proxy()
    client = httpx.AsyncClient(proxy=active_proxy, verify=False, follow_redirects=True, headers=proxy_headers, timeout=60.0)
    upstream_request = client.build_request("GET", url)

    try:
        response = await client.send(upstream_request, stream=True)
        if response.status_code not in (200, 206):
            await response.aclose()
            await client.aclose()
            raise HTTPException(status_code=400, detail="Forbidden or Error from upstream")
        try:
            enforce_known_size(response.headers)
        except HTTPException:
            await response.aclose()
            await client.aclose()
            raise
    except Exception as e:
        await client.aclose()
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=400, detail=str(e))

    async def iterfile():
        bytes_sent = 0
        try:
            async for chunk in response.aiter_bytes(chunk_size=65536):
                bytes_sent += len(chunk)
                if bytes_sent > MAX_DOWNLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="文件体积超出下载限制。")
                yield chunk
        finally:
            await response.aclose()
            await client.aclose()

    media_type = "video/mp4" if ext == "mp4" else f"audio/{ext}" if ext in ["m4a", "mp3"] else "application/octet-stream"
    return StreamingResponse(
        iterfile(),
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="downloaded_file.{ext}"',
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/proxy_image")
async def proxy_image(url: str):
    """代理抓取有防盗链限制的平台封面缩略图"""
    if not url:
        raise HTTPException(status_code=400, detail="Missing image url")

    active_proxy = get_active_proxy()
    client = httpx.AsyncClient(
        proxy=active_proxy,
        verify=False,
        follow_redirects=True,
        timeout=10.0,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
            "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
        },
    )

    referer_map = {
        "cdninstagram.com": "https://www.instagram.com/",
        "instagram.com": "https://www.instagram.com/",
        "fbcdn.net": "https://www.facebook.com/",
        "facebook.com": "https://www.facebook.com/",
    }
    for domain, referer in referer_map.items():
        if domain in url:
            client.headers["Referer"] = referer
            client.headers["Origin"] = referer.rstrip("/")
            break

    try:
        response = await client.get(url)
        if response.status_code != 200:
            raise HTTPException(status_code=404, detail="Image not found")
        content_type = response.headers.get("content-type", "image/jpeg")
        return Response(content=response.content, media_type=content_type, headers={"Cache-Control": "public, max-age=86400"})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=404, detail="Proxy image failed")
    finally:
        await client.aclose()


@app.get("/api/download_merged")
def download_merged_video(
    url: str,
    format_id: str,
    background_tasks: BackgroundTasks,
    video_url: str | None = None,
    audio_url: str | None = None,
):
    """本地音视频合并接口：Instagram 走直链封装，其余平台由 yt-dlp 原生无损混流"""
    if not url or not format_id:
        raise HTTPException(status_code=400, detail="Missing url or format_id")
    if not merge_semaphore.acquire(blocking=False):
        raise HTTPException(status_code=429, detail="当前混流任务繁忙，请稍后再试。")

    temp_dir = tempfile.mkdtemp(prefix="video_merge_")
    out_path = os.path.join(temp_dir, "video.mp4")
    ffmpeg_exe, _ = get_or_fetch_platform_executables_else_raise()
    active_proxy = get_active_proxy()
    merged_success = False

    # 方案一：Instagram（Node 无头嗅探分离流）优先走直链 -c copy 无损合流
    if video_url and "instagram.com" in url.lower():
        try:
            logger.info("Directly merging Instagram media streams via CDN URLs...")
            v_temp = os.path.join(temp_dir, "stream_v.mp4")
            a_temp = os.path.join(temp_dir, "stream_a.m4a") if audio_url else None

            headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
            with httpx.Client(proxy=active_proxy, verify=False, timeout=90.0) as client:
                resp_v = client.get(video_url, headers=headers)
                resp_v.raise_for_status()
                with open(v_temp, "wb") as f:
                    f.write(resp_v.content)

                if a_temp and audio_url:
                    resp_a = client.get(audio_url, headers=headers)
                    resp_a.raise_for_status()
                    with open(a_temp, "wb") as f:
                        f.write(resp_a.content)

            needs_scale = ("720p" in format_id) or ("480p" in format_id)
            if not needs_scale:
                copy_cmd = [ffmpeg_exe, "-y", "-i", v_temp]
                if a_temp:
                    copy_cmd.extend(["-i", a_temp])
                copy_cmd.extend(["-c", "copy", "-movflags", "+faststart", out_path])
                p_copy = subprocess.run(copy_cmd, capture_output=True, text=True, timeout=60)
                if p_copy.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                    merged_success = True

            if not merged_success:
                if "1080p" in format_id:
                    scale_filter = "scale=-2:1080"
                elif "720p" in format_id:
                    scale_filter = "scale=-2:720"
                elif "480p" in format_id:
                    scale_filter = "scale=-2:480"
                else:
                    scale_filter = "scale='trunc(iw/2)*2:trunc(ih/2)*2'"

                merge_cmd = [ffmpeg_exe, "-y", "-i", v_temp]
                if a_temp:
                    merge_cmd.extend(["-i", a_temp])
                merge_cmd.extend([
                    "-vf", scale_filter,
                    "-c:v", "libx264",
                    "-pix_fmt", "yuv420p",
                    "-preset", "veryfast",
                    "-crf", "22",
                    "-c:a", "aac",
                    "-b:a", "192k",
                    "-movflags", "+faststart",
                    out_path,
                ])
                p = subprocess.run(merge_cmd, capture_output=True, text=True, timeout=60)
                if p.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 0:
                    merged_success = True
                else:
                    logger.warning("Direct ffmpeg merge failed: %s", p.stderr)

            if merged_success:
                if os.path.exists(v_temp):
                    os.remove(v_temp)
                if a_temp and os.path.exists(a_temp):
                    os.remove(a_temp)
        except Exception as e:
            logger.warning("Direct stream merge error: %s", e)

    if not merged_success and "instagram.com" in url.lower():
        shutil.rmtree(temp_dir, ignore_errors=True)
        merge_semaphore.release()
        raise HTTPException(status_code=400, detail="Instagram 视频流处理失败，请重新点击 Search 刷新解析后再试。")

    # 方案二：YouTube / X / Facebook / TikTok 直接使用 yt-dlp 原生下载并无损混流
    if not merged_success:
        cookies_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cookies.txt")
        base_cmd = [
            sys.executable,
            "-m", "yt_dlp",
            "--no-warnings",
            "--no-check-certificate",
            "-f", format_id,
            "--merge-output-format", "mp4",
            "--ffmpeg-location", ffmpeg_exe,
            "-o", out_path,
        ]
        if shutil.which("node"):
            base_cmd.extend(["--js-runtimes", "node"])

        is_yt = ("youtube.com" in url.lower() or "youtu.be" in url.lower())
        if active_proxy:
            base_cmd.extend(["--proxy", active_proxy])
        elif is_yt and is_local_port_open(40000):
            base_cmd.extend(["--proxy", "socks5://127.0.0.1:40000"])

        if os.path.exists(cookies_file):
            base_cmd.extend(["--cookies", cookies_file])

        client_rotation = [None, "android", "ios"] if is_yt else [None, None]
        process = None
        for idx, pclient in enumerate(client_rotation):
            attempt_cmd = list(base_cmd)
            if pclient:
                attempt_cmd.extend(["--extractor-args", f"youtube:player_client={pclient}"])
            attempt_cmd.append(url)
            try:
                process = subprocess.run(attempt_cmd, capture_output=True, text=True, timeout=MERGE_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                shutil.rmtree(temp_dir, ignore_errors=True)
                merge_semaphore.release()
                raise HTTPException(status_code=504, detail="视频合并超时，请稍后重试。")

            if process.returncode == 0:
                break
            if idx + 1 < len(client_rotation):
                logger.warning("yt-dlp 第 %d 次合并下载失败，等待 2 秒后切换客户端重试...", idx + 1)
                time.sleep(2)

        if not process or process.returncode != 0:
            stderr_tail = strip_ansi(process.stderr)[-2000:] if process else "Unknown error"
            logger.warning("Merge failed for url=%s format_id=%s stderr=%s", url, format_id, stderr_tail)
            shutil.rmtree(temp_dir, ignore_errors=True)
            merge_semaphore.release()
            raise HTTPException(status_code=500, detail=f"本地合成失败: {stderr_tail}")

    if not os.path.exists(out_path):
        files = os.listdir(temp_dir)
        if files:
            out_path = os.path.join(temp_dir, files[0])
        else:
            shutil.rmtree(temp_dir, ignore_errors=True)
            merge_semaphore.release()
            raise HTTPException(status_code=500, detail="合成完成后未找到输出文件")

    if os.path.getsize(out_path) > MAX_DOWNLOAD_BYTES:
        shutil.rmtree(temp_dir, ignore_errors=True)
        merge_semaphore.release()
        limit_mb = MAX_DOWNLOAD_BYTES // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"合成文件超过 {limit_mb} MB 限制。")

    def cleanup_temp_dir():
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        finally:
            merge_semaphore.release()

    background_tasks.add_task(cleanup_temp_dir)
    return FileResponse(
        out_path,
        media_type="video/mp4",
        headers={
            "Content-Disposition": 'attachment; filename="downloaded_merged_video.mp4"',
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8001)
