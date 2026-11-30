@echo off
cd /d "%~dp0.."
.\.venv\Scripts\python tools\hunter_test.py
echo.
pause
