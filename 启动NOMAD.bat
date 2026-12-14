@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "HOST=127.0.0.1"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" server.py
) else if exist "..\.venv\Scripts\python.exe" (
  "..\.venv\Scripts\python.exe" server.py
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 server.py
  ) else (
    python server.py
  )
)
if errorlevel 1 (
  echo.
  echo 启动失败，请检查 Python 3 是否可用，以及端口是否已占用。
  pause
)
