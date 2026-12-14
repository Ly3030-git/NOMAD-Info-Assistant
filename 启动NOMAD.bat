@echo off
chcp 65001 >nul
cd /d "%~dp0"
set HOST=127.0.0.1
where python >nul 2>nul
if %errorlevel%==0 (
  python server.py
) else (
  where py >nul 2>nul
  if %errorlevel%==0 (
    py server.py
  ) else (
    echo.
    echo   未找到 Python。请先安装 Python 3 并加入 PATH。
    echo.
    pause
  )
)
