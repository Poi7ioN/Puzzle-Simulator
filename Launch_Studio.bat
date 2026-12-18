@echo off
cd /d "%~dp0"
set "PYTHONPATH=%~dp0"
title Puzzle Simulator - Local Studio
echo Starting Puzzle Simulator Studio on http://127.0.0.1:8767 ...
"F:\Trading Agent\.venv\Scripts\python.exe" -m dashboard.server --open
if errorlevel 1 (
    echo.
    echo Studio exited with an error. Check the log above.
    pause
)
