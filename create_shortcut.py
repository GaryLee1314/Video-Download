# -*- coding: utf-8 -*-
"""
在 Windows 桌面创建【BM 视频下载】快捷方式
快捷方式直接指向虚拟环境中的 pythonw.exe，彻底无黑框启动
"""
import sys
import io
import os
import winreg
import subprocess
from pathlib import Path

# 设置控制台字符集兼容
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def get_desktop_path() -> str:
    """从 Windows 注册表获取真实的桌面绝对路径（兼容 OneDrive 桌面同步与自定义路径）"""
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders",
        )
        desktop, _ = winreg.QueryValueEx(key, "Desktop")
        winreg.CloseKey(key)
        if os.path.exists(desktop):
            return desktop
    except Exception:
        pass
    # 备用方案：用户主目录下的 Desktop 文件夹
    return os.path.join(os.path.expanduser("~"), "Desktop")


def create_shortcut():
    project_dir = Path(__file__).parent.resolve()

    # 指向虚拟环境中的 pythonw.exe（无命令行黑框的 Python 解释器）
    pythonw = project_dir / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        # 若未找到虚拟环境 pythonw，则使用通用 pythonw
        pythonw = Path(sys.executable).parent / "pythonw.exe"

    launcher = project_dir / "launcher.py"
    icon = project_dir / "icon.ico"

    desktop = get_desktop_path()
    shortcut_path = os.path.join(desktop, "BM 视频下载.lnk")

    # 转义路径反斜杠，供 PowerShell 脚本安全拼接
    def ps_escape(p):
        return str(p).replace("\\", "\\\\")

    ps_code = f"""
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut('{ps_escape(shortcut_path)}')
$sc.TargetPath       = '{ps_escape(pythonw)}'
$sc.Arguments        = '"{ps_escape(launcher)}"'
$sc.WorkingDirectory = '{ps_escape(project_dir)}'
$sc.IconLocation     = '{ps_escape(icon)}'
$sc.Description      = 'BM Video DownLoad - 本地视频下载器'
$sc.Save()
"""
    # 写入临时的 UTF-16 LE 脚本，防止 PowerShell 对中文路径乱码
    tmp_ps1 = project_dir / "_temp_shortcut.ps1"
    tmp_ps1.write_text(ps_code, encoding="utf-16")

    result = subprocess.run(
        ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(tmp_ps1)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    tmp_ps1.unlink(missing_ok=True)

    if os.path.exists(shortcut_path):
        print("[成功] 桌面快捷方式已成功创建/更新！")
        print(f"       快捷方式位置: {shortcut_path}")
        print(f"       启动目标: {pythonw}")
        print(f"       执行脚本: {launcher}")
        print("\n现在您只需在桌面双击【BM 视频下载】图标即可直接使用！")
    else:
        print("[失败] 快捷方式创建失败！")
        if result.stderr:
            print(f"错误信息: {result.stderr}")


if __name__ == "__main__":
    create_shortcut()
