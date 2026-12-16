@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Smart Border Security System - Setup
echo ==================================================================
echo   Smart Border Security System - ONE-TIME SETUP
echo.
echo   Installs everything this project needs:
echo     1. Python 3.12            (if not installed)
echo     2. Python packages        (Flask, MediaPipe, OpenCV, ...)
echo     3. Arduino IDE 2          (if not installed)
echo     4. ESP32 board package + all Arduino libraries
echo.
echo   Needs internet. First time takes about 15-40 minutes.
echo   Close Arduino IDE before continuing.
echo ==================================================================
echo.
pause

REM ---------------- 1. Python ----------------
echo.
echo [1/4] Python 3.10 - 3.12 ...
call :findpython
if not defined PY (
  echo Python 3.12 not found - installing it with winget...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  call :findpython
)
if not defined PY (
  echo [ERROR] Could not install Python automatically.
  echo Install Python 3.12 from https://www.python.org/downloads/
  echo ^(tick "Add python.exe to PATH"^), then run SETUP.bat again.
  goto :fail
)
echo Using Python: %PY%

REM ---------------- 2. Python packages ----------------
echo.
echo [2/4] Python packages (about 300 MB download)...
if not exist "venv\Scripts\python.exe" (
  %PY% -m venv venv
  if errorlevel 1 goto :fail
)
"venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :fail
REM opencv-python clashes with opencv-contrib-python (which has cv2.face) - remove it if present
"venv\Scripts\python.exe" -m pip show opencv-python >nul 2>&1
if not errorlevel 1 (
  "venv\Scripts\python.exe" -m pip uninstall -y opencv-python
  "venv\Scripts\python.exe" -m pip install --force-reinstall --no-deps opencv-contrib-python==4.11.0.86
)
"venv\Scripts\python.exe" -c "import cv2, mediapipe, flask, qrcode; assert hasattr(cv2, 'face'); print('Python packages OK')"
if errorlevel 1 goto :fail

REM ---------------- 3. Arduino IDE ----------------
echo.
echo [3/4] Arduino IDE 2 ...
call :findarduino
if not defined ARDUINO_OK (
  echo Arduino IDE not found - installing it with winget...
  winget install -e --id ArduinoSA.IDE.stable --accept-package-agreements --accept-source-agreements
  call :findarduino
)
if not defined ARDUINO_OK (
  echo [ERROR] Could not install Arduino IDE automatically.
  echo Install Arduino IDE 2 from https://www.arduino.cc/en/software and run SETUP.bat again.
  goto :fail
)
echo Arduino IDE found.

REM ---------------- 4. ESP32 board + libraries ----------------
echo.
echo [4/4] ESP32 board package + Arduino libraries ...
call "firmware\install_arduino_libraries.bat" nopause
if errorlevel 1 goto :fail

echo.
echo ==================================================================
echo   SETUP COMPLETE
echo.
echo   Next steps:
echo   1. Wire the hardware          - see CONNECTIONS.md
echo   2. Start the website          - double-click START.bat
echo   3. In both .ino files set WIFI_SSID, WIFI_PASS, SERVER_URL
echo      (START.bat shows the SERVER_URL) - see CHANGE_LAPTOP_OR_WIFI.md
echo   4. Upload both sketches with Arduino IDE
echo.
echo   If Arduino IDE shows no COM port when the ESP32 is plugged in,
echo   install the USB driver for your board (CP210x or CH340).
echo ==================================================================
echo.
pause
exit /b 0

:fail
echo.
echo ==================================================================
echo   SETUP STOPPED - see the error above.
echo   Check the internet connection and run SETUP.bat again.
echo   Help: INSTALL.md
echo ==================================================================
echo.
pause
exit /b 1

REM ---------------- helpers ----------------
:findpython
set "PY="
for %%V in (3.12 3.11 3.10) do if not defined PY (
  py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
)
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY (
  python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1 && set "PY=python"
)
exit /b 0

:findarduino
set "ARDUINO_OK="
if exist "%ProgramFiles%\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe" set "ARDUINO_OK=1"
if exist "%LOCALAPPDATA%\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe" set "ARDUINO_OK=1"
exit /b 0
