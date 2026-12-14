@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "HOST=127.0.0.1"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" update.py
) else if exist "..\.venv\Scripts\python.exe" (
  "..\.venv\Scripts\python.exe" update.py
) else (
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 update.py
  ) else (
    python update.py
  )
)
if errorlevel 1 (
  echo.
  echo 更新失败，请检查 Python 3 或网络连接。
  pause
)
