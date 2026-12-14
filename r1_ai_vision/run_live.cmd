@echo off
rem Double-click this to open the live detection window on the local camera.
rem Any extra flags are passed through, e.g.  run_live.cmd --source webcam:1
cd /d "%~dp0"
title R1 AI Vision - live camera
python -u app.py --source webcam --topmost %*
echo.
echo Vision stopped. Press any key to close this console.
pause >nul
