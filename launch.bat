@echo off
cd /d "%~dp0"

:: 检查本地 8001 端口是否已经提供服务 (避免重复启动导致端口占用崩溃)
netstat -ano | findstr :8001 >nul
if %errorlevel% neq 0 (
    echo Starting BM Video DownLoad Engine...
    :: 在后台拉起 FastAPI/uvicorn 底层服务
    start /b uv run python -m uvicorn main:app --host 127.0.0.1 --port 8001
    :: 等待 Python 引擎加载完毕
    timeout /t 2 /nobreak >nul
)

:: 拉起极简客户端微端！
if exist "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" (
    "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --app=http://127.0.0.1:8001
) else if exist "C:\Program Files\Microsoft\Edge\Application\msedge.exe" (
    "C:\Program Files\Microsoft\Edge\Application\msedge.exe" --app=http://127.0.0.1:8001
) else (
    start http://127.0.0.1:8001
)
