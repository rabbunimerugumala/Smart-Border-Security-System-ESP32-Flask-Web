# Smart Border Security System

A border check post that verifies a person with **4 checks in order: UID → Fingerprint → Face → QR pass**.
ESP32 boards handle the hardware (fingerprint sensor, LCD, LEDs, gate, QR camera); a Windows laptop
runs the website, face recognition and the database. Everything runs locally, with no cloud.

---

## Start here (new computer)

| Step | Do this |
|---|---|
| 1 | Double-click **`SETUP.bat`**: installs everything (Python, packages, Arduino IDE, ESP32 board, libraries) |
| 2 | Wire the hardware using **[CONNECTIONS.md](CONNECTIONS.md)** |
| 3 | Double-click **`START.bat`**: starts the website (the ESP32 boards find it automatically) |
| 4 | Put the Wi-Fi name + password in the 2 ESP32 files and upload (see [QUICK_START.md](QUICK_START.md)) |

Full step-by-step: **[QUICK_START.md](QUICK_START.md)**

---

## Which file do I need?

### Install and run
| File | Use it when |
|---|---|
| `SETUP.bat` | first time on a computer, or something is missing (safe to run again) |
| `START.bat` | every day, to start the website |
| [QUICK_START.md](QUICK_START.md) | setting up for the first time (5 short steps) |
| [INSTALL.md](INSTALL.md) | `SETUP.bat` failed, or you want to install each part by hand |
| `firmware/install_arduino_libraries.bat` | only the Arduino part is missing (board package + 5 libraries) |
| `requirements.txt` | list of Python packages (`SETUP.bat` installs it) |

### Hardware
| File | Use it when |
|---|---|
| [CONNECTIONS.md](CONNECTIONS.md) | **wiring**: every wire in one table, parts list, wiring checks |
| [docs/HARDWARE_CONNECTIONS.md](docs/HARDWARE_CONNECTIONS.md) | more wiring detail: pinout drawing, power design, assembly order |
| [firmware/README.md](firmware/README.md) | uploading the ESP32 code, LCD/LED/buzzer meanings, Serial debug commands |
| `firmware/esp32_main_controller/esp32_main_controller.ino` | code for the main ESP32 (upload with Arduino IDE) |
| `firmware/esp32_cam_qr/esp32_cam_qr.ino` | code for the ESP32-CAM (upload with Arduino IDE) |

### When something changes
| File | Use it when |
|---|---|
| [CHANGE_LAPTOP_OR_WIFI.md](CHANGE_LAPTOP_OR_WIFI.md) | the **Wi-Fi or laptop changed**, or the LCD says *Finding laptop*: what to change (only Wi-Fi name/password) |

### Using the system
| File | Use it when |
|---|---|
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | enrolling people, checking people at the gate, managing records, demo script |

### Understanding and presenting the project
| File | Use it when |
|---|---|
| [docs/Smart_Border_Security_System_Guide.pdf](docs/Smart_Border_Security_System_Guide.pdf) | **5-page PDF**: how it works, diagrams, connections, tech stack. Best to read or share |
| [TECH_STACK.md](TECH_STACK.md) | what technology is used and why (short) |
| [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md) | how it works inside: flows, state machine, database, face recognition, security |
| [docs/VIVA_QA.md](docs/VIVA_QA.md) | questions and answers for a presentation / viva |
| [docs/PROJECT_DETAILS.md](docs/PROJECT_DETAILS.md) | complete technical reference (everything in one long page) |

---

## Folder overview
```
SETUP.bat / START.bat        install once / start daily
QUICK_START.md, INSTALL.md   setup guides
CONNECTIONS.md               wiring
CHANGE_LAPTOP_OR_WIFI.md     Wi-Fi or laptop changed
TECH_STACK.md                technology used and why
docs/                        PDF guide, user guide, design, viva Q&A, full details
firmware/                    ESP32 code + Arduino library installer
instance/                    created on first run: database, face photos, QR key (back this up)
```

> **Keep the `instance` folder safe.** It holds all enrolled people. Copy it to move the data to
> another laptop. If it's deleted, printed QR passes stop working.
