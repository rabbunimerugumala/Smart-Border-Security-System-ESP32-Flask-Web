@echo off
cd /d "%~dp0"
title Smart Border Security System - Server
if not exist "venv\Scripts\python.exe" (
  echo Setup has not been run yet. Double-click SETUP.bat first.
  pause
  exit /b 1
)
echo ==================================================================
echo   Smart Border Security System
echo   The website opens in your browser in a few seconds.
echo   KEEP THIS WINDOW OPEN while using the system. Close it to stop.
echo ==================================================================
start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 8; Start-Process 'http://localhost:5000'"
"venv\Scripts\python.exe" app.py
echo.
echo The server has stopped.
pause
