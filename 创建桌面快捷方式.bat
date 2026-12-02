@echo off
chcp 65001 >nul
title 创建【BM 视频下载】桌面快捷方式

echo 正在为您在桌面生成【BM 视频下载】快捷方式图标...
cd /d "%~dp0"

uv run python create_shortcut.py

echo.
pause
