# -*- coding: utf-8 -*-
"""
BM Video DownLoad - 本地启动器与系统托盘管理程序
功能：
  - 启动后自动检查并后台静默拉起 FastAPI/uvicorn 服务（无黑框弹窗）
  - 自动通过 Edge App 独立应用模式或默认浏览器打开主界面
  - 系统托盘常驻猫咪图标，支持双击打开界面、右键打开/退出等操作
  - 退出托盘时自动停止后台服务，释放系统资源
"""

import os
import sys
import time
import socket
import shutil
import subprocess
import threading
import webbrowser
import urllib.request
from pathlib import Path

# 切换工作目录至项目根目录，确保相对路径准确
PROJECT_DIR = Path(__file__).parent.resolve()
os.chdir(PROJECT_DIR)

import pystray
from PIL import Image

# ─────────────────── 基础配置 ───────────────────
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8001
SERVER_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"
APP_TITLE = "BM Video DownLoad"

# ─────────────────── 全局状态 ───────────────────
_server_process: subprocess.Popen | None = None
_tray_icon: pystray.Icon | None = None


def _is_port_in_use(port: int) -> bool:
    """检查指定端口是否已被占用（服务是否已在运行）"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((SERVER_HOST, port)) == 0


def _start_server() -> None:
    """在后台静默启动 uvicorn 服务（完全无命令行黑框）"""
    global _server_process

    # 如果服务已经运行，无需重复启动
    if _is_port_in_use(SERVER_PORT):
        return

    # 优先使用当前虚拟环境中的 Python 或 uvicorn 执行
    venv_pythonw = PROJECT_DIR / ".venv" / "Scripts" / "pythonw.exe"
    venv_python = PROJECT_DIR / ".venv" / "Scripts" / "python.exe"

    if venv_python.exists():
        cmd = [
            str(venv_python),
            "-m", "uvicorn",
            "main:app",
            "--host", SERVER_HOST,
            "--port", str(SERVER_PORT),
        ]
    else:
        cmd = [
            "uv", "run", "uvicorn",
            "main:app",
            "--host", SERVER_HOST,
            "--port", str(SERVER_PORT),
        ]

    # Windows 专属：CREATE_NO_WINDOW 隐藏控制台黑框
    CREATE_NO_WINDOW = 0x08000000

    log_path = PROJECT_DIR / "local-uvicorn.log"
    log_file = open(log_path, "a", encoding="utf-8", errors="replace")

    _server_process = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_DIR),
        creationflags=CREATE_NO_WINDOW,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )


def _find_edge_path() -> Path | None:
    """寻找本地安装的 Microsoft Edge 浏览器路径"""
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        Path(os.environ.get("LocalAppData", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
    ]
    for path in candidates:
        if path.exists():
            return path
    which_edge = shutil.which("msedge")
    if which_edge:
        return Path(which_edge)
    return None


def open_client_window() -> None:
    """优先以 Edge App 极简独立窗口模式唤起，体验如同原生桌面软件"""
    edge_exe = _find_edge_path()
    if edge_exe:
        try:
            subprocess.Popen([str(edge_exe), f"--app={SERVER_URL}"])
            return
        except Exception:
            pass
    # 若无 Edge 或唤起失败，回退至系统默认浏览器
    webbrowser.open(SERVER_URL)


def _wait_and_open_client() -> None:
    """等待后台服务准备就绪后，自动唤起客户端主界面"""
    for _ in range(30):
        try:
            with urllib.request.urlopen(SERVER_URL, timeout=1) as resp:
                if resp.status == 200:
                    open_client_window()
                    return
        except Exception:
            time.sleep(0.5)
    # 若超时仍未探测成功，依然尝试打开
    open_client_window()


def _load_tray_icon_image() -> Image.Image:
    """加载托盘图标图像，优先使用生成的 icon.ico，若不存在则回退至 static/Cat.png"""
    ico_path = PROJECT_DIR / "icon.ico"
    png_path = PROJECT_DIR / "static" / "Cat.png"

    if ico_path.exists():
        try:
            return Image.open(ico_path)
        except Exception:
            pass

    if png_path.exists():
        try:
            return Image.open(png_path)
        except Exception:
            pass

    # 兜底：纯色图标
    img = Image.new("RGBA", (64, 64), (60, 120, 240, 255))
    return img


# ─────────────────── 托盘菜单交互事件 ───────────────────

def _on_open_client(icon: pystray.Icon, item: pystray.MenuItem) -> None:
    """菜单点击：打开主界面窗口"""
    open_client_window()


def _on_open_browser(icon: pystray.Icon, item: pystray.MenuItem) -> None:
    """菜单点击：在系统默认浏览器中打开"""
    webbrowser.open(SERVER_URL)


def _on_open_folder(icon: pystray.Icon, item: pystray.MenuItem) -> None:
    """菜单点击：打开项目根目录"""
    os.startfile(str(PROJECT_DIR))


def _on_quit(icon: pystray.Icon, item: pystray.MenuItem) -> None:
    """退出托盘常驻，并终止后台服务进程"""
    global _server_process
    icon.stop()

    if _server_process and _server_process.poll() is None:
        _server_process.terminate()
        try:
            _server_process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            _server_process.kill()

    os._exit(0)


# ─────────────────── 主程序入口 ───────────────────

def main() -> None:
    global _tray_icon

    # 单实例保护：若后台服务已在运行，直接唤起主窗口并秒级退出当前进程，彻底避免重复挂载导致系统卡顿
    if _is_port_in_use(SERVER_PORT):
        open_client_window()
        sys.exit(0)

    # 首次启动：
    # 1. 在后台静默拉起 FastAPI/uvicorn 服务
    _start_server()

    # 2. 异步检测服务健康并唤起前端窗口
    threading.Thread(target=_wait_and_open_client, daemon=True).start()

    # 3. 初始化并运行系统唯一的托盘守护进程
    icon_image = _load_tray_icon_image()
    menu = pystray.Menu(
        pystray.MenuItem("🚀 打开主界面", _on_open_client, default=True),
        pystray.MenuItem("🌐 浏览器打开", _on_open_browser),
        pystray.MenuItem("📁 打开项目目录", _on_open_folder),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("❌ 退出程序", _on_quit),
    )

    _tray_icon = pystray.Icon(
        name="BM_Video_Downloader",
        icon=icon_image,
        title=f"{APP_TITLE} (运行中)\n双击打开主界面",
        menu=menu,
    )

    _tray_icon.run()


if __name__ == "__main__":
    main()
