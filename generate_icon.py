# -*- coding: utf-8 -*-
"""
生成 Windows 高清多尺寸图标文件 icon.ico
基于项目自带的 static/Cat.png
"""
import sys
import io
from pathlib import Path
from PIL import Image

# 解决 Windows 控制台编码问题
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

def generate_ico():
    # 获取项目根目录路径
    project_dir = Path(__file__).parent.resolve()
    source_png = project_dir / "static" / "Cat.png"
    target_ico = project_dir / "icon.ico"

    if not source_png.exists():
        print(f"[错误] 找不到源图片: {source_png}")
        return

    # 打开源图像并转为 RGBA 模式
    img = Image.open(source_png).convert("RGBA")

    # 包含 Windows 常见所有清晰度尺寸
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
    
    # 保存为包含多分辨率的 ico 文件
    img.save(target_ico, format="ICO", sizes=sizes)
    print(f"[成功] 图标已成功生成: {target_ico}")

if __name__ == "__main__":
    generate_ico()
