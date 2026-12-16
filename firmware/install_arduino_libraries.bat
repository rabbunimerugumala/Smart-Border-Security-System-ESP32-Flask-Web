@echo off
REM ==================================================================
REM  Smart Border Security System - one-click Arduino setup (Windows)
REM  Installs the ESP32 board package + ALL libraries used by the
REM  firmware, at the tested versions, then test-compiles both sketches.
REM
REM  Needs: Arduino IDE 2 installed (it contains arduino-cli) + internet.
REM  Run:   double-click this file (close Arduino IDE first).
REM         (SETUP.bat in the project folder runs this automatically.)
REM ==================================================================
setlocal
set "URL=https://espressif.github.io/arduino-esp32/package_esp32_index.json"

REM ---- find arduino-cli (inside Arduino IDE 2, or on PATH) ----
set "CLI="
for %%P in (
  "%ProgramFiles%\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe"
  "%LOCALAPPDATA%\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe"
) do if exist %%P set "CLI=%%~P"
if not defined CLI for /f "delims=" %%P in ('where arduino-cli 2^>nul') do set "CLI=%%P"
if not defined CLI (
  echo [ERROR] arduino-cli not found. Install Arduino IDE 2 from https://www.arduino.cc/en/software
  goto :fail
)
echo Using: "%CLI%"
echo.

echo [1/4] ESP32 board package (esp32 by Espressif 4.0.0) - first time this downloads a lot, please wait...
"%CLI%" core update-index --additional-urls "%URL%" || goto :fail
"%CLI%" core install esp32:esp32@4.0.0 --additional-urls "%URL%" || goto :fail
echo.

echo [2/4] Libraries from the Arduino Library Manager...
"%CLI%" lib update-index || goto :fail
"%CLI%" lib install "Adafruit Fingerprint Sensor Library@2.1.4" "LiquidCrystal_I2C@2.0.0" "ESP32Servo@6.0.0" "ArduinoJson@7.4.3" || goto :fail
echo.

echo [3/4] ESP32QRCodeReader (bundled, tested copy in firmware\libraries)...
REM Not in the Library Manager, and the GitHub release does not compile here,
REM so the tested copy shipped with this project is copied into the libraries folder.
set "ARDUSER="
for /f "usebackq delims=" %%D in (`"%CLI%" config get directories.user`) do set "ARDUSER=%%D"
if not defined ARDUSER goto :fail
if exist "%ARDUSER%\libraries\ESP32QRCodeReader" rmdir /s /q "%ARDUSER%\libraries\ESP32QRCodeReader"
xcopy "%~dp0libraries\ESP32QRCodeReader" "%ARDUSER%\libraries\ESP32QRCodeReader\" /E /I /Y /Q >nul || goto :fail
echo Copied to "%ARDUSER%\libraries\ESP32QRCodeReader"
echo.

echo [4/4] Test-compiling both sketches...
"%CLI%" compile -b esp32:esp32:esp32 "%~dp0esp32_main_controller" || goto :fail
"%CLI%" compile -b esp32:esp32:esp32cam "%~dp0esp32_cam_qr" || goto :fail
echo.
echo ==================================================================
echo  DONE - board package and all libraries installed, both sketches compile.
echo  Next: open Arduino IDE, set WIFI_SSID / WIFI_PASS / SERVER_URL, upload.
echo ==================================================================
goto :end

:fail
echo.
echo [ERROR] A step failed (see the message above). Check the internet connection,
echo close Arduino IDE, and run this file again.
echo.
if /i not "%~1"=="nopause" pause
endlocal & exit /b 1

:end
echo.
if /i not "%~1"=="nopause" pause
