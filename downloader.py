import yt_dlp
import logging
import requests
import re
import os
import shutil
import socket
import time

def strip_ansi(text: str) -> str:
    """清理 yt-dlp 等命令行工具输出中的 ANSI 颜色控制序列"""
    return re.sub(r'\x1b\[[0-9;]*m', '', text)

logging.basicConfig(level=getattr(logging, os.getenv("LOG_LEVEL", "WARNING").upper(), logging.WARNING))
logger = logging.getLogger(__name__)

def is_local_port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

# cookies 文件路径（优先使用文件，其次从浏览器读取）
COOKIES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cookies.txt')

def _parse_host_port(proxy_str: str) -> tuple[str, int]:
    try:
        raw = proxy_str.split('://')[-1].split('/')[0]
        if '@' in raw:
            raw = raw.split('@')[-1]
        if ':' in raw:
            h, p = raw.split(':', 1)
            return h, int(p)
        return raw, 80
    except Exception:
        return '', 0

def get_active_proxy() -> str | None:
    """智能检测本机/服务器当前真实可用的代理地址"""
    env_keys = ['IG_PROXY_URL', 'HTTPS_PROXY', 'HTTP_PROXY', 'ALL_PROXY', 'https_proxy', 'http_proxy', 'all_proxy']
    for k in env_keys:
        val = os.getenv(k)
        if val and val.strip():
            candidate = val.strip()
            host, port = _parse_host_port(candidate)
            if host and port and is_local_port_open(port, host):
                return candidate

    if os.name == 'nt':
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
            )
            enable, _ = winreg.QueryValueEx(key, "ProxyEnable")
            server, _ = winreg.QueryValueEx(key, "ProxyServer")
            winreg.CloseKey(key)
            if enable == 1 and server:
                server_str = str(server).strip()
                if '=' in server_str:
                    for part in server_str.split(';'):
                        if part.startswith(('http=', 'https=')):
                            server_str = part.split('=', 1)[1]
                            break
                host, port = _parse_host_port(server_str)
                if host and port and is_local_port_open(port, host):
                    return f"http://{host}:{port}"
        except Exception:
            pass

    candidates = [
        ("127.0.0.1", 3067, "http"),
        ("127.0.0.1", 18080, "http"),
        ("127.0.0.1", 7890, "http"),
        ("127.0.0.1", 7897, "http"),
        ("127.0.0.1", 10808, "socks5"),
        ("127.0.0.1", 10809, "http"),
        ("127.0.0.1", 40000, "socks5"),
    ]
    for host, port, proto in candidates:
        if is_local_port_open(port, host):
            return f"{proto}://{host}:{port}"

    return None

def get_cookie_opts() -> dict:
    """获取 yt-dlp 的 cookies 配置：有 cookies.txt 就用，没有就不加"""
    if os.path.exists(COOKIES_FILE):
        logger.info(f"[Cookies] 使用 cookies 文件: {COOKIES_FILE}")
        return {'cookiefile': COOKIES_FILE}
    else:
        logger.info("[Cookies] cookies.txt 不存在，跳过 cookies 配置")
        return {}


def youtube_cobalt_fallback(url: str) -> dict:
    """
    可选的 YouTube 自建 Cobalt 兜底方案。
    仅当环境变量 COBALT_API_URL 已配置自建实例地址时触发（支持逗号分隔多个地址及可选 COBALT_API_KEY），未配置则直接跳过。
    """
    raw_urls = os.getenv("COBALT_API_URL", "").strip()
    if not raw_urls:
        return {"success": False}

    instances = [u.strip().rstrip("/") for u in raw_urls.split(",") if u.strip()]
    if not instances:
        return {"success": False}

    result = {
        "success": False,
        "title": "YouTube Video",
        "thumbnail": "/static/icon-192.png",
        "platform": "youtube",
        "formats": []
    }

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    api_key = os.getenv("COBALT_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Api-Key {api_key}"

    qualities = ["1080", "720", "480", "360"]
    for api_base in instances:
        try:
            for quality in qualities:
                payload = {
                    "url": url,
                    "videoQuality": quality,
                    "youtubeVideoCodec": "h264",
                    "downloadMode": "auto",
                    "filenameStyle": "basic",
                }
                resp = requests.post(f"{api_base}/", json=payload, headers=headers, timeout=15)
                if resp.status_code != 200:
                    logger.warning(f"[Cobalt] 自建实例返回 {resp.status_code}: {resp.text[:200]}")
                    break

                data = resp.json()
                status = data.get("status")
                if status in ("tunnel", "redirect"):
                    download_url = data.get("url", "")
                    filename = data.get("filename", "")
                    if filename and not result["formats"]:
                        result["title"] = filename.rsplit(".", 1)[0] if "." in filename else filename
                    if download_url:
                        result["formats"].append({
                            "resolution": f"{quality}p",
                            "url": download_url,
                            "ext": "mp4",
                            "has_audio": True,
                            "has_video": True,
                            "cobalt": True,
                        })
                elif status == "picker":
                    for item in data.get("picker", []):
                        item_url = item.get("url", "")
                        if item_url:
                            result["formats"].append({
                                "resolution": f"{quality}p",
                                "url": item_url,
                                "ext": "mp4",
                                "has_audio": True,
                                "has_video": True,
                                "cobalt": True,
                            })
                    break
                elif status == "error":
                    break

            if result["formats"]:
                result["success"] = True
                return result
        except Exception as e:
            logger.warning(f"[Cobalt] 请求自建实例失败 ({api_base}): {e}")

    return {"success": False}


def parse_instagram_node_fallback(url: str, platform: str) -> dict:
    """Instagram 后备无头浏览器降级解析方案（当 yt-dlp 失败时兜底调用）"""
    try:
        import subprocess
        import json
        import os
        
        node_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ig_node_module')
        env = os.environ.copy()
        active_proxy = get_active_proxy()
        if active_proxy:
            env['IG_PROXY_URL'] = active_proxy
        result_process = subprocess.run(
            ['node', 'index.js', url],
            cwd=node_dir,
            capture_output=True,
            text=False,
            timeout=60,
            env=env
        )
        
        stdout_text = (result_process.stdout or b'').decode('utf-8', errors='replace').strip()
        stderr_text = (result_process.stderr or b'').decode('utf-8', errors='replace').strip()

        if result_process.returncode == 0 and stdout_text:
            try:
                # 寻找第一个 '{' 和最后一个 '}'，避免潜在的 stderr 或控制台前置输出干扰
                first_brace = stdout_text.find('{')
                last_brace = stdout_text.rfind('}')
                if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
                    clean_json_str = stdout_text[first_brace:last_brace+1]
                    data = json.loads(clean_json_str)
                else:
                    data = json.loads(stdout_text)

                media_list = data.get('media_details', [])
                formats = []
                for m in media_list:
                    m_url = m.get('url')
                    if not m_url: continue
                    a_url = m.get('audio_url') or ''
                    needs_merge = m.get('needs_merge', False) or bool(a_url and m_url != a_url)
                    
                    # 1. 1080p 超清（Full HD 高清画质）
                    formats.append({
                        "url": m_url,
                        "audio_url": a_url,
                        "needs_merge": True,
                        "format_id": "dash_merge_1080p",
                        "ext": "mp4",
                        "resolution": "1080p (Full HD 超清)",
                        "has_video": True,
                        "has_audio": True
                    })

                    # 2. 720p 高清（标准高清）
                    formats.append({
                        "url": m_url,
                        "audio_url": a_url,
                        "needs_merge": True,
                        "format_id": "dash_merge_720p",
                        "ext": "mp4",
                        "resolution": "720p (HD 高清)",
                        "has_video": True,
                        "has_audio": True
                    })

                    # 3. 480p 标清（小体积快速传输）
                    formats.append({
                        "url": m_url,
                        "audio_url": a_url,
                        "needs_merge": True,
                        "format_id": "dash_merge_480p",
                        "ext": "mp4",
                        "resolution": "480p (SD 标清)",
                        "has_video": True,
                        "has_audio": True
                    })

                    # 4. 独立音频选项（提取原声音轨/BGM）
                    if a_url:
                        formats.append({
                            "url": a_url,
                            "audio_url": "",
                            "needs_merge": False,
                            "format_id": "dash_audio_only",
                            "ext": "m4a",
                            "resolution": "Audio Only (提取原声/BGM)",
                            "has_video": False,
                            "has_audio": True
                        })
                
                post_info = data.get('post_info', {})
                fallback_title = post_info.get('caption') or 'Instagram Video'
                fallback_thumb = '/static/icon-192.png'
                if media_list and media_list[0].get('thumbnail'):
                    fallback_thumb = media_list[0].get('thumbnail')
                
                if formats:
                    return {
                        "success": True,
                        "platform": platform,
                        "original_url": url,
                        "title": fallback_title,
                        "thumbnail": fallback_thumb,
                        "formats": formats
                    }
                else:
                    raise Exception("Media list parsing revealed no valid URLs.")
            except json.JSONDecodeError:
                raise Exception(f"Failed to parse node output: {stdout_text}")
        else:
            stderr_msg = stderr_text
            logger.error(f"Node IG extraction failed Error: {stderr_msg}")
            friendly_error = "未能嗅探到公开视频流。请确认该贴文为公开可见，且本地代理网络正常连通。"
            return {
                "success": False,
                "error": f"Instagram 免登录解析失败: {friendly_error}",
                "platform": "instagram",
                "formats": []
            }
    except Exception as e:
        logger.error(f"Instagram node extraction timeout or crashed: {e}")
        return {
            "success": False,
            "error": "Instagram 视频解析超时，请检查本地代理是否已开启（如 Clash/V2Ray）",
            "platform": "instagram",
            "formats": []
        }

def extract_video_info(url: str, platform: str) -> dict:

    if platform == 'tiktok':
        api_url = 'https://www.tikwm.com/api/'
        tikwm_headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36'
        }
        # 采用 GET 请求，遇到 API 限流（code == -1）时等待 6 秒最多重试 4 次，失败降级走 yt-dlp
        for attempt in range(4):
            try:
                resp = requests.get(api_url, params={'url': url, 'hd': 1}, headers=tikwm_headers, timeout=15)
                if resp.status_code != 200 or not resp.text.strip():
                    logger.warning(f"Tikwm 返回异常状态 {resp.status_code}，降级走 yt-dlp 提取")
                    break
                data = resp.json()
                if data.get('code') == -1 and attempt < 3:
                    logger.warning(f"Tikwm 触发频率限制 (code=-1)，等待 6 秒后第 {attempt + 2} 次重试...")
                    time.sleep(6)
                    continue
                if data.get('code') == 0:
                    vid_data = data.get('data', {})
                    result = {
                        "success": True,
                        "title": vid_data.get('title', f"{platform.capitalize()} Video"),
                        "thumbnail": vid_data.get('cover', ''),
                        "platform": platform,
                        "formats": []
                    }

                    play_url = vid_data.get('play')
                    hdplay_url = vid_data.get('hdplay')

                    if hdplay_url:
                        result['formats'].append({
                            "resolution": "HD",
                            "url": hdplay_url,
                            "ext": "mp4",
                            "has_audio": True
                        })
                    if play_url:
                        result['formats'].append({
                            "resolution": "SD",
                            "url": play_url,
                            "ext": "mp4",
                            "has_audio": True
                        })

                    if result['formats']:
                        return result
                break
            except Exception as e:
                logger.warning(f"Tikwm 第 {attempt + 1} 次解析失败: {e}")
                if attempt < 3:
                    time.sleep(3)

    # Instagram 优先使用内置免登录嗅探引擎；若在无浏览器/受限容器环境失败，继续回退尝试 yt-dlp
    ig_fallback_err = None
    if platform == 'instagram':
        logger.info("[Instagram] 采用原生免登录嗅探提取引擎，无需任何个人账号...")
        ig_res = parse_instagram_node_fallback(url, platform)
        if ig_res.get("success"):
            return ig_res
        ig_fallback_err = ig_res.get("error")
        logger.warning(f"[Instagram] Node 提取通道失败，回退尝试 yt-dlp: {ig_fallback_err}")




    ydl_opts: dict = {
        'skip_download': True,
        'extract_flat': False,
        'nocheckcertificate': True,
        'quiet': True,
        'no_warnings': True,
        **get_cookie_opts(),  # 注入 cookies 配置（解决 YouTube 机器人检测）
    }

    # 若系统已安装 Node.js，则启用 node 作为 yt-dlp 的 JS Challenge 运行时
    if shutil.which('node'):
        ydl_opts['js_runtimes'] = {'node': {}}


    # 针对 YouTube 进行网络保护，挂载本地 WARP SOCKS5 代理隧道避开云平台 IP 检测
    active_p = get_active_proxy()
    if active_p:
        ydl_opts['proxy'] = active_p
    elif platform == 'youtube':
        if is_local_port_open(40000):
            ydl_opts['proxy'] = 'socks5://127.0.0.1:40000'
        else:
            logger.warning("[YouTube] Local SOCKS proxy is not available; trying direct connection")



    try:
        # YouTube 客户端轮换策略：默认（web/自动）失败后，依次切换 android 与 ios 客户端重试
        client_rotation = [None, ['android'], ['ios']] if platform == 'youtube' else [None]
        info_dict = None
        last_err = None
        for idx, player_clients in enumerate(client_rotation):
            attempt_opts = dict(ydl_opts)
            if player_clients:
                attempt_opts['extractor_args'] = {'youtube': {'player_client': player_clients}}
            try:
                with yt_dlp.YoutubeDL(attempt_opts) as ydl:
                    info_dict = ydl.extract_info(url, download=False)
                break
            except Exception as extract_err:
                last_err = extract_err
                if idx + 1 < len(client_rotation):
                    next_client = client_rotation[idx + 1]
                    logger.warning(f"[{platform}] 客户端 {player_clients or ['default']} 解析失败，切换至 {next_client} 重试...")
                    time.sleep(2)
        if info_dict is None and last_err is not None:
            raise last_err

        # 提取缩略图的深度容错
        raw_thumb = info_dict.get('thumbnail')
        if not raw_thumb and info_dict.get('thumbnails'):
            # 取第一个或最后一个有效图片
            raw_thumb = info_dict['thumbnails'][0].get('url')
        
        final_thumb = raw_thumb if raw_thumb else ''

        result = {
            "success": True,
            "title": info_dict.get('title', 'Unknown Title'),
            "thumbnail": final_thumb,
            "duration": info_dict.get('duration', 0),
            "platform": platform,
            "formats": []
        }
        
        formats = info_dict.get('formats', [])
        selected_formats = []
        
        # 先找最好的纯音频
        audio_formats = [f for f in formats if f.get('vcodec') == 'none' and f.get('acodec') != 'none']
        best_audio = None
        if audio_formats:
            best_audio = sorted(audio_formats, key=lambda x: x.get('abr') or 0, reverse=True)[0]
            selected_formats.append({
                "resolution": "Audio Only",
                "height": -1,  # 设置为负数保证排序在底部
                "url": best_audio.get('url'),
                "ext": best_audio.get('ext', 'm4a'),
                "has_audio": True,
                "has_video": False,
                "needs_merge": False,
                "format_id": best_audio.get('format_id')
            })
        
        for f in formats:
            if f.get('protocol') in ['m3u8_native', 'm3u8']:
                continue  # 跳过不稳定的 m3u8，yt-dlp 会有更好的 format 代替
            
            vcodec = f.get('vcodec')
            acodec = f.get('acodec')
            height = f.get('height')
            
            # 跳过纯音频流（已经在开头处理过了）
            if vcodec == 'none':
                continue
                
            # 过滤掉低于 360p 的画质
            if height is None or height < 360:
                continue
            
            res = f"{height}p"
            video_url = f.get('url')
            ext = f.get('ext', 'mp4')
            format_id = f.get('format_id')
            
            # 严格判断是否真实包含音频轨道（排除 None、空字符及 'none'）
            has_audio = bool(acodec and str(acodec).strip().lower() != 'none')
            needs_merge = False
            
            # 如果只有画面没有声音，且存在最佳音频流，则标记为需要本地合并
            if not has_audio and best_audio:
                has_audio = True
                needs_merge = True
                format_id = f"{format_id}+{best_audio.get('format_id')}"
            elif platform == 'tiktok':
                # TikTok 回退 yt-dlp 时，媒体直链绑定提取会话 Cookie，走本地合成接口确保稳定拉流
                needs_merge = True
            
            selected_formats.append({
                "resolution": res,
                "height": height,
                "url": video_url,
                "audio_url": best_audio.get('url') if needs_merge and best_audio else None,
                "ext": 'mp4' if needs_merge else ext,
                "has_audio": has_audio,
                "needs_merge": needs_merge,
                "format_id": format_id
            })

        selected_formats.sort(key=lambda x: x['height'], reverse=True)
        
        unique_resolutions = {}
        for sf in selected_formats:
            if sf['resolution'] == "Audio Only":
                unique_resolutions["Audio Only"] = sf
                continue
                
            # 使用分辨率和是否有声音共同作为 Key，保障有声与无声版本共存
            key = f"{sf['resolution']}_{sf['has_audio']}"
            if key not in unique_resolutions:
                unique_resolutions[key] = sf
                
        final_formats = []
        for key, fmt in unique_resolutions.items():
            if 'height' in fmt:
                fmt.pop('height', None)
            
            if 'has_video' not in fmt:
                fmt['has_video'] = True
                
            final_formats.append(fmt)
            
        result['formats'] = final_formats
        
        if not result['formats'] and info_dict.get('url'):
            result['formats'].append({
                "resolution": "Best",
                "url": info_dict.get('url'),
                "ext": info_dict.get('ext', 'mp4'),
                "has_audio": True
            })

        if not result['formats']:
            raise RuntimeError("No downloadable video formats found.")
        
        return result

    except Exception as e:
        logger.error(f"Error extracting video info via yt-dlp for {url}: {e}")

        if platform == 'youtube':
            # 若配置了自建 Cobalt 实例（COBALT_API_URL），则尝试兜底；未配置则直接跳过
            cobalt_res = youtube_cobalt_fallback(url)
            if cobalt_res.get('success'):
                return cobalt_res

            err_msg = strip_ansi(str(e))
            if 'not a bot' in err_msg.lower() or 'sign in' in err_msg.lower():
                friendly_msg = "YouTube 对当前网络/代理出口触发了人机验证，请在代理客户端切换节点后重试；其他平台（TikTok、Instagram、X、Facebook）不受影响。"
            else:
                friendly_msg = f"YouTube 视频解析失败：{err_msg}"
            return {
                "success": False,
                "error": friendly_msg
            }

        if platform == 'instagram' and ig_fallback_err:
            return {
                "success": False,
                "error": ig_fallback_err
            }

        return {
            "success": False,
            "error": strip_ansi(str(e))
        }

