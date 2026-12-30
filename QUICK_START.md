# Quick Start: Smart Border Security System

Everything installs with **one double-click**. You need a Windows 10/11 laptop with a webcam and internet
(for the first setup only).

---

## 1. Install everything (once)
**Double-click `SETUP.bat`** in the project folder and wait (15-40 minutes the first time).

It installs, only if missing:

| | What | Used for |
|---|---|---|
| 1 | Python 3.12 | runs the website |
| 2 | Python packages (`requirements.txt`) | Flask, MediaPipe, OpenCV, QR codes, database |
| 3 | Arduino IDE 2 | uploading code to the ESP32 boards |
| 4 | ESP32 board package + 5 Arduino libraries | fingerprint, LCD, servo, JSON, QR reader |

At the end it test-compiles both ESP32 programs and shows **SETUP COMPLETE**.

> If something fails, run `SETUP.bat` again. It skips what is already installed.
> Manual steps for every part are in [INSTALL.md](INSTALL.md).

### Already have some of it installed?
`SETUP.bat` checks each part and only installs what is missing or wrong. Just run it:

| This computer already has... | What `SETUP.bat` does |
|---|---|
| Nothing | installs everything |
| Python 3.10 / 3.11 / 3.12 | uses it, no new Python |
| Python 3.13 or newer only | installs Python 3.12 next to it (3.13+ can't run MediaPipe) |
| Arduino IDE 2, but **no libraries** | keeps the IDE, adds the ESP32 board package + all 5 libraries |
| Arduino IDE 2 with **some libraries** | installs the missing ones and switches the others to the tested versions |
| Old Arduino IDE 1.8 | installs Arduino IDE 2 next to it (the libraries are shared) |
| Everything | checks it and test-compiles the firmware (takes a few minutes) |

**Only need the Arduino part?** Double-click `firmware\install_arduino_libraries.bat`. It installs
the ESP32 board package and all 5 libraries into the existing Arduino IDE 2.

**Older Windows without `winget`?** If Python or Arduino IDE can't be installed automatically,
`SETUP.bat` shows the download link. Install that one item, then run `SETUP.bat` again.

## 2. Wire the hardware
Follow **[CONNECTIONS.md](CONNECTIONS.md)**: one table with every wire. The keypad needs no resistors.

## 3. Start the website
**Double-click `START.bat`.** The website opens in the browser (http://localhost:5000).
Keep the black window open while using the system.

When Windows Firewall asks, click **Allow** (tick both Private and Public).

## 4. Upload the ESP32 code
In Arduino IDE open each file, set the Wi-Fi name and password at the top, and click **Upload**.
**No IP address is needed**: the boards find the laptop by themselves.
```cpp
const char* WIFI_SSID  = "your-wifi-name";
const char* WIFI_PASS  = "your-wifi-password";
const char* SERVER_URL = "";      // keep empty = find the laptop automatically
```

| File | Board (Tools → Board) |
|---|---|
| `firmware/esp32_main_controller/esp32_main_controller.ino` | ESP32 Dev Module |
| `firmware/esp32_cam_qr/esp32_cam_qr.ino` | AI Thinker ESP32-CAM |

The laptop and both ESP32 boards must be on the **same 2.4 GHz Wi-Fi**.

## 5. Use it
1. Website → **Hardware**: both boards should show **ONLINE**.
2. **New Enrollment**: details → face (webcam) → fingerprint (sensor) → UID + QR pass.
3. **Border Checkpoint**: type the UID → finger → face → show QR → **ACCESS GRANTED**.

---

| Need help with | Read |
|---|---|
| Wi-Fi or laptop changed | [CHANGE_LAPTOP_OR_WIFI.md](CHANGE_LAPTOP_OR_WIFI.md) |
| Full manual install / problems | [INSTALL.md](INSTALL.md) |
| How it works, tech stack | [docs/Smart_Border_Security_System_Guide.pdf](docs/Smart_Border_Security_System_Guide.pdf) |
| Daily use of the website | [docs/USER_GUIDE.md](docs/USER_GUIDE.md) |
