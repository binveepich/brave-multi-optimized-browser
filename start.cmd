@echo off
cd /d "%~dp0"
python -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>nul
if errorlevel 1 (
  echo Python 3.10 or later is required: https://www.python.org/downloads/
  pause
  exit /b 1
)
if not exist app\brave.exe (
  python -m brave_multi.fetch
  if errorlevel 1 (
    pause
    exit /b 1
  )
)
start "" pythonw -m brave_multi %*
