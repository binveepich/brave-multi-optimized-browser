@echo off
cd /d "%~dp0"
python -m brave_multi.fetch --update
pause
