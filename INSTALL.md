# Installation Guide (Windows laptop)

Everything you need to install on a laptop to run the Smart Border Security System.
Do it once per laptop. It takes about 20-30 minutes, mostly downloads.

> ### ⚡ Easy way: one click
> Double-click **`SETUP.bat`** in the project folder. It installs everything below automatically
> (Python 3.12, packages, Arduino IDE, ESP32 board package, all libraries) and test-compiles the firmware.
> Then double-click **`START.bat`** to run the website. The rest of this page is the manual way and
> a troubleshooting reference.

---

## What to install

| # | Software | Why | Download |
|---|---|---|---|
| 1 | **Python 3.12** | runs the website / server | https://www.python.org/downloads/ (3.10, 3.11 or 3.12. **Not 3.13 or 3.14**) |
| 2 | **Arduino IDE 2** | uploads code to the ESP32 boards | https://www.arduino.cc/en/software |
| 3 | **USB driver** for the ESP32 | so Windows sees the board as a COM port | CP210x: https://www.silabs.com/developer-tools/usb-to-uart-bridge-vcp-drivers · CH340: search "CH340 driver" (install the one matching the chip on your board) |
| 4 | **Chrome or Edge** | website + webcam | already on most laptops |
| 5 | Git *(optional)* | to download / update the project from GitHub | https://git-scm.com/download/win |

---

## Part A: Website (Python)

**1. Install Python**
- Run the installer and **tick "Add python.exe to PATH"** at the bottom of the first screen.
- Check: open **Command Prompt** and type `python --version`. It should print `Python 3.12.x`.

**2. Get the project**
- With Git:
  ```bat
  git clone https://github.com/rabbunimerugumala/Smart-Border-Security-System-ESP32-Flask-Web.git border_security_system
  ```
- Or on GitHub: **Code → Download ZIP**, then unzip it.

**3. Install the packages** (in Command Prompt):
```bat
cd border_security_system
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```
This downloads about 300 MB (MediaPipe, OpenCV, Flask...). Wait for it to finish without red errors.

**4. Start the website**
```bat
python app.py
```
- When Windows Firewall asks, click **Allow access**.
- Open **http://localhost:5000** in Chrome or Edge.

**Every time after that,** you only need:
```bat
cd border_security_system
venv\Scripts\activate
python app.py
```

### Python packages used (from `requirements.txt`)
| Package | Version | Used for |
|---|---|---|
| Flask | 3.0.3 | the web server and pages |
| Werkzeug | 3.1.9 | Flask's request handling |
| Flask-SQLAlchemy / SQLAlchemy | 3.1.1 / 2.1.9 | SQLite database |
| qrcode[pil] + Pillow | 7.4.2 / 10.4.0 | QR pass images |
| mediapipe | **0.10.21** | face detection (Google MediaPipe Face Mesh) |
| opencv-contrib-python | 4.11.0.86 | face recognition (LBPH), image processing |
| numpy | 1.26.4 | image arrays (needed by OpenCV / MediaPipe) |
| protobuf | 4.25.9 | needed by MediaPipe |

> **Keep these versions.** MediaPipe 0.10.30+ removed the Face Mesh API this project uses.
> Never also install `opencv-python`: it breaks `opencv-contrib-python`.

---

## Part B: ESP32 boards (Arduino IDE)

**1. Install Arduino IDE 2** and open it.

**2. Add ESP32 boards**
- **File → Preferences → Additional boards manager URLs**, paste:
  `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
- **Tools → Board → Boards Manager**, search **esp32**, install **"esp32 by Espressif Systems"** (tested: 4.0.0).

**3. Install the libraries**: **Sketch → Include Library → Manage Libraries**, search and install:

| Library | Author | Tested version |
|---|---|---|
| Adafruit Fingerprint Sensor Library | Adafruit | 2.1.4 |
| LiquidCrystal I2C | Frank de Brabander | 2.0.0 |
| ESP32Servo | Kevin Harrington | 6.0.0 |
| ArduinoJson | Benoit Blanchon | **7.x** (7.4.3) |
| ESP32QRCodeReader | RuiSantosdotme fork of alvarowolfx's library | 1.1.0 (fork, commit dcd2fb0) |

If the IDE asks "install dependencies too?", click **Install all**.

> **ESP32QRCodeReader is not in the Library Manager.** Use the
> [RuiSantosdotme fork](https://github.com/RuiSantosdotme/ESP32QRCodeReader) (the original v1.1.0 release
> doesn't compile with ESP32 core 4.x): GitHub **Code → Download ZIP**, then in Arduino IDE
> **Sketch → Include Library → Add .ZIP Library**. A tested copy is also in `firmware/libraries/`.
> **Shortcut:** `firmware/install_arduino_libraries.bat` installs the board package and all 5 libraries in one go.

**4. Board settings**

| | Main controller | ESP32-CAM |
|---|---|---|
| File | `firmware/esp32_main_controller/esp32_main_controller.ino` | `firmware/esp32_cam_qr/esp32_cam_qr.ino` |
| Tools → Board | **ESP32 Dev Module** | **AI Thinker ESP32-CAM** |
| Upload Speed | 115200 (safe) | 115200 |
| Partition Scheme | Default | Huge APP (3MB No OTA) |
| Port | the COM port that appears when you plug in the board | |

**5. Set Wi-Fi and laptop IP** in both `.ino` files (see [CHANGE_LAPTOP_OR_WIFI.md](CHANGE_LAPTOP_OR_WIFI.md)):
```cpp
const char* WIFI_SSID  = "your-wifi";
const char* WIFI_PASS  = "your-password";
const char* SERVER_URL = "http://<laptop-ip>:5000";
```

**6. Upload** each board, then open **Tools → Serial Monitor** at **115200**.

---

## Part C: Check everything works

| Check | Expected |
|---|---|
| `python app.py` | prints `Open on this laptop : http://localhost:5000` |
| Website → **Hardware** page | ESP32 Controller **ONLINE**, Fingerprint **Detected**, ESP32-CAM **ONLINE** |
| ESP32 Serial Monitor | `[FP] R307S detected`, `[WIFI] connected`, no `connection refused` |
| LCD | `Border CheckPost` / `UID on laptop` |
| Website → **New Enrollment** | webcam starts at the face step |

---

## Common install problems

| Problem | Fix |
|---|---|
| `python` is not recognized | reinstall Python with **"Add to PATH"** ticked, then open a new Command Prompt |
| `No matching distribution found for mediapipe` | your Python is 3.13 or newer → install **Python 3.12** |
| `venv\Scripts\activate` blocked in PowerShell | use **Command Prompt (cmd)**, or run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once |
| `module 'cv2' has no attribute 'face'` | `pip uninstall opencv-python opencv-contrib-python -y` then `pip install -r requirements.txt` |
| No COM port in Arduino IDE | install the CP210x or CH340 driver; use a **data** USB cable |
| Upload fails / stops partway | Upload Speed 115200; unplug the 5V wire to VIN while uploading; hold **BOOT** when "Connecting..." |
| `JsonDocument` not found when compiling | ArduinoJson must be **version 7** |
| Webcam doesn't start | open the site as `http://localhost:5000` on the laptop itself and allow camera permission |
