# Smart Border Security System
### IoT-Based Multi-Factor Biometric Border Check Post: B.Tech ECE Final Year Project

> A person crossing the border is verified by **4 factors in strict order**:
> **UID on keypad → Fingerprint → Face → Signed QR pass.**
> Hardware (ESP32 + sensors) and software (Flask website on a laptop) work together over Wi-Fi.
> All data is stored **locally** (SQLite). No cloud or internet needed after installation.

---

## 🚀 Quick start
1. Double-click **`SETUP.bat`**: installs Python, all packages, Arduino IDE, the ESP32 board package and all libraries.
2. Double-click **`START.bat`**: starts the website.
3. Set the Wi-Fi name + password in the two `.ino` files and upload (no IP needed). Details: **[QUICK_START.md](../QUICK_START.md)**.

## 📚 Documentation index

| Document | What's inside |
|---|---|
| **docs/PROJECT_DETAILS.md** (this file) | Overview, features, workflows, connections summary, setup, usage, troubleshooting |
| **[docs/Smart_Border_Security_System_Guide.pdf](Smart_Border_Security_System_Guide.pdf)** | 📄 **5-page PDF**: how it works, diagrams, all connections, tech stack and why: for reading / presenting |
| **[QUICK_START.md](../QUICK_START.md)** | ⭐ **Start here**: one-click setup (`SETUP.bat`), run (`START.bat`), upload, use |
| **[INSTALL.md](../INSTALL.md)** | ⭐ **What to install on a laptop** (Python, packages, Arduino IDE, ESP32 libraries) step by step |
| **[TECH_STACK.md](../TECH_STACK.md)** | ⭐ **What technology is used and why**: short summary for presentation |
| **[CHANGE_LAPTOP_OR_WIFI.md](../CHANGE_LAPTOP_OR_WIFI.md)** | ⭐ **Wi-Fi or laptop changed?** What to change (only the Wi-Fi name/password; the IP is found automatically) |
| **[CONNECTIONS.md](../CONNECTIONS.md)** | ⭐ **Final wiring: every wire in one table**, board header view, keypad (no resistors), parts, wiring checks |
| [docs/SYSTEM_DESIGN.md](SYSTEM_DESIGN.md) | Architecture, sequence and state diagrams, database, face algorithm, security design |
| [docs/HARDWARE_CONNECTIONS.md](HARDWARE_CONNECTIONS.md) | Parts list, pinout diagram, every wire, power design, assembly + test order |
| [firmware/README.md](../firmware/README.md) | Both ESP32 sketches explained, libraries, upload, LCD/LED/buzzer meanings, serial debug |
| [docs/USER_GUIDE.md](USER_GUIDE.md) | Operator manual: enrolling, checking, managing people, demo script |
| [docs/VIVA_QA.md](VIVA_QA.md) | 30+ viva questions with answers |

---

## 1. Abstract
Manual border checks depend on visually inspecting ID cards, which can be forged, borrowed or stolen.
This project builds a low-cost **integrated check post** that combines:
- **something you know**: a 6-digit UID typed on a keypad,
- **something you are**: fingerprint (R307S) **and** face (Google MediaPipe + OpenCV),
- **something you have**: a QR pass that is cryptographically signed by the server.

An **ESP32** controls the keypad, fingerprint sensor, LCD, LEDs, buzzer and a servo gate. An
**ESP32-CAM** reads the QR pass. A **laptop** runs the Flask web portal, which enrolls people, runs face
recognition, makes every decision, and keeps an audit log. Access is granted only when all four factors
belong to the same enrolled identity.

## 2. Features
- ✅ **Enrollment portal**: personal details → face capture (5 MediaPipe-checked photos) →
  fingerprint enrolled on the sensor **from the website** → UID + printable QR pass generated automatically
- ✅ **Live checkpoint screen**: 4-step tracker, person details, auto face check, countdown timer
- ✅ **Secure IDs**: UID (digits 0-6 only) with a check digit; QR signed with HMAC-SHA256 (fake QRs rejected); QR re-issue
- ✅ **Face 1:1 + 1:N matching**: must match the claimed person *and* no one else better
- ✅ **Duplicate protection**: same fingerprint or same ID document cannot be enrolled twice
- ✅ **Audit trail**: every GRANTED/DENIED with failed stage, reason and face score; CSV export
- ✅ **Admin control**: block/unblock, re-capture face, re-enroll finger, edit, delete
- ✅ **Hardware debug page**: board online status, IP, Wi-Fi signal, live device event log
- ✅ **Test without hardware**: built-in simulator panel
- ✅ **Government-style light theme**, fully **mobile friendly** (no sideways scrolling), works offline
- ✅ **Robust firmware**: no blocking loops, Wi-Fi auto-reconnect, timeouts, serial self-test commands

---

## 3. System architecture
```
 ┌──────────────── ESP32 DevKit V1 (Main Controller) ───────────────┐
 │  4x4 Keypad ──┐                                   ┌── 16x2 I2C LCD │
 │  R307S Finger ┼──► ESP32 (Wi-Fi) ─────────────────┼── 3 LEDs       │
 │               │                                   ├── Buzzer       │
 │               │                                   └── Servo (gate) │
 └───────────────┼───────────────────────────────────────────────────┘
                 │  HTTP/JSON over Wi-Fi (poll every 300 ms)
                 ▼
 ┌────────────────────────── LAPTOP ───────────────────────────────┐
 │  Flask server (app.py)                                           │
 │   ├─ Gate state machine (gate.py)  ← single source of truth      │
 │   ├─ Face engine: MediaPipe + LBPH ← laptop webcam (browser)     │
 │   ├─ Identity: UID + signed QR                                   │
 │   └─ SQLite database (instance/border.db) + face samples         │
 │  Website: Home · Checkpoint · Enrollment · People · Logs · HW    │
 └─────────────────────────────────────────────────────────────────┘
                 ▲
                 │  HTTP/JSON over Wi-Fi (QR text + heartbeat)
 ┌───────────────┴──────────┐
 │ ESP32-CAM (QR scanner)    │
 └──────────────────────────┘
```
**Design principle:** the ESP32 boards are *thin clients*. They read sensors and display what the server
says. All decisions, the database and the secret key stay on the laptop.
Details: [docs/SYSTEM_DESIGN.md](SYSTEM_DESIGN.md).

---

## 4. Working flow

### 4.1 New person: Enrollment (website `/enroll`)
```
 ┌──────────────┐   ┌──────────────┐   ┌───────────────────┐   ┌──────────────────┐
 │ 1. DETAILS   │──►│ 2. FACE      │──►│ 3. FINGERPRINT    │──►│ 4. UID + QR PASS │
 │ form on      │   │ laptop webcam│   │ R307S via ESP32   │   │ print / download │
 │ website      │   │ 5 photos,    │   │ LCD: Place →      │   │ status → ACTIVE  │
 │ UID auto-    │   │ MediaPipe    │   │ Remove → Place    │   │                  │
 │ generated    │   │ quality check│   │ again → Enrolled  │   │                  │
 └──────────────┘   └──────────────┘   └───────────────────┘   └──────────────────┘
   PENDING until both face and fingerprint are saved
```

### 4.2 Existing person: Border crossing (website `/checkpoint`)
```
   IDLE  "Enter UID + #"
     │ 1. person types UID on keypad  → server: valid? registered? active?
     ▼                                  laptop shows details (no photo / no QR)
   WAITING_FINGER  STEP green flash + beep (3 tries, 60 s)
     │ 2. finger on R307S → matched slot == person's slot?
     ▼
   WAITING_FACE    STEP green flash + beep (3 tries, 60 s)
     │ 3. laptop webcam auto-captures → MediaPipe + LBPH match?
     ▼
   WAITING_QR      STEP green flash + beep (60 s)
     │ 4. QR pass shown to ESP32-CAM → same UID + valid signature?
     ▼
   GRANTED  STEP green flash, then GRANTED green, 2 long beeps, servo opens 5 s ──► back to IDLE after 6 s

   Any failure ──► DENIED: RED LED, 3 beeps, reason on LCD + website, logged
   Keypad D = cancel · website "Reset checkpoint"
```

---

## 5. Hardware

### 5.1 Components

| Component | Qty | Role |
|---|---|---|
| ESP32 DevKit V1 (30-pin) | 1 | main controller |
| ESP32-CAM AI-Thinker (OV2640) + programmer | 1 | QR scanner |
| R307S fingerprint sensor | 1 | factor 2 |
| 4x4 membrane keypad | 1 | factor 1 (UID) |
| 16x2 LCD + I2C backpack | 1 | instructions |
| LEDs: 2 green (STEP, GRANTED) + 1 red, no resistors | 3 | progress / result |
| Active buzzer (direct, no transistor) | 1 | audio feedback |
| SG90 servo | 1 | gate barrier |
| 470 µF + 100 µF capacitors | 2 | servo / CAM supply |
| 5V 2A adapter(s) + MB102 | 1-2 | power |
| Laptop with webcam | 1 | server + face check |

### 5.2 Connections: ESP32 DevKit V1 (conflict-free)

| Component | Pin | → ESP32 | Power |
|---|---|---|---|
| **R307S** | TX / RX | **GPIO35 (ESP RX) / GPIO17 (ESP TX)** | 5V, GND |
| **LCD I2C** | SDA / SCL | **GPIO21 / GPIO22** | 5V, GND |
| **Keypad rows** | R1 R2 R3 R4 (ribbon 1-4) | **GPIO32, 33, 4, 26** (internal pull-ups, no resistors) | – |
| **Keypad cols** | C1 C2 C3 C4 (ribbon 5-8) | **GPIO27, 14, 12, 13** | – |
| **LED Green STEP** | long leg (no resistor) | **GPIO23** | short leg GND |
| **LED Green GRANTED** | long leg (no resistor) | **GPIO2** | short leg GND |
| **LED Red DENIED** | long leg (no resistor) | **GPIO15** | short leg GND |
| **Buzzer** | + (direct) | **GPIO5** | − to GND |
| **Servo SG90** | signal (orange) | **GPIO16** | 5V rail + 470 µF, GND |

**ESP32-CAM:** 5V (own 2A supply + 100 µF) and GND (common). Everything else is on-board.

The 8 keypad wires go to 8 neighbouring pins on the left header (D32 → D13), so the ribbon plugs straight in.
Free: GPIO 34, 36, 39. Not used: GPIO 0 (boot button), 1/3 (USB serial), 6-11 (flash).
Don't hold a keypad key while powering on (GPIO12 is a boot pin).

### 5.3 Power
```
5V 2A ─► MB102 ─► 5V rail ─┬─ ESP32 VIN ─┬─ R307S ─┬─ LCD ─┬─ Buzzer ─┬─ Servo (+470 µF)
                                                                     
5V 2A ─► ESP32-CAM 5V (+100 µF)
ALL GROUNDS COMMON
```
Main rail ≈ 0.3 A typical, ~1.2 A peak (servo start).
Full wiring diagrams, assembly order and per-component tests: [docs/HARDWARE_CONNECTIONS.md](HARDWARE_CONNECTIONS.md).

---

## 6. Software setup (Windows laptop)
**Requirements:** Python **3.10-3.12** (MediaPipe 0.10.21 has no 3.13 wheels), webcam, Chrome/Edge.
Full step-by-step install (Python + Arduino IDE + libraries): **[INSTALL.md](../INSTALL.md)**.
```bat
cd border_security_system
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Output:
```
==============================================================
  Smart Border Security System
  Open on this laptop : http://localhost:5000
  Laptop address      : http://192.168.1.69:5000
  ESP32 boards find this laptop automatically (UDP 5005)
  Device key          : BSS-DEVICE-2026
==============================================================
```
- Use the website **on the laptop at `http://localhost:5000`** (browsers allow the webcam only on localhost/HTTPS).
- **Windows Firewall:** allow Python (tick Private **and** Public), or the ESP32 cannot reach the laptop (TCP 5000, UDP 5005).
- Do not install `opencv-python` alongside `opencv-contrib-python` (`cv2.face` needs contrib).
- The database, face samples and QR secret key are created automatically in `instance/`.

## 7. Firmware setup (summary)
1. Arduino IDE 2 → Boards Manager: **esp32 by Espressif** (tested on core 4.0.0).
2. Libraries: **Adafruit Fingerprint Sensor Library, LiquidCrystal I2C, ESP32Servo, ArduinoJson 7, ESP32QRCodeReader**.
3. In **both** sketches set `WIFI_SSID`, `WIFI_PASS` (2.4 GHz). Leave `SERVER_URL = ""` (the laptop is found automatically). `DEVICE_KEY` must match config.py.
4. Upload `firmware/esp32_main_controller` → board **ESP32 Dev Module**.
5. Upload `firmware/esp32_cam_qr` → board **AI Thinker ESP32-CAM**, PSRAM enabled,
   partition **Huge APP**, GPIO0→GND while uploading.
6. New database? Type `fpclear` once in the main controller's Serial Monitor.

Complete firmware explanation: [firmware/README.md](../firmware/README.md).

---

## 8. Using the system

| Page | Purpose |
|---|---|
| **Home** `/` | today's stats, hardware status, quick actions, recent activity |
| **Border Checkpoint** `/checkpoint` | live verification screen (keep open during operation) |
| **New Enrollment** `/enroll` | 4-step enrollment wizard |
| **Enrolled People** `/people` | search; open digital pass; block / re-issue QR / re-enroll / delete |
| **Audit Logs** `/logs` | full history, filter, CSV export |
| **Hardware** `/hardware` | ESP32 + ESP32-CAM status, live event log, firmware settings to copy |

**Keypad** (when `HARDWARE_KEYPAD = True`): `0-6` type UID · `*` backspace · `A` clear · `#` submit · `D` cancel.

**Meaning of outputs:**

| Output | Meaning |
|---|---|
| STEP green LED flash (1.2 s) + beep | one step passed: UID ✓ / Finger ✓ / Face ✓ / QR ✓ |
| STEP green LED blinking | place your finger on the sensor |
| GRANTED green LED + 2 long beeps + gate opens | ACCESS GRANTED |
| Red LED + 3 long beeps | a step failed → ACCESS DENIED (reason on LCD) |
| Red LED short flash + 2 beeps | fingerprint not matched, try again |
| Red LED slow blink | laptop server not reachable |

Step-by-step operator instructions and a demo script: [docs/USER_GUIDE.md](USER_GUIDE.md).

### UID entry mode: laptop or ESP32 keypad (button)
The **UID entry** button at the top of the **Border Checkpoint** and **Hardware** pages decides where
step 1 (the UID) is typed:

| Button | UID typed on | ESP32 keypad | LCD (idle) |
|---|---|---|---|
| **Laptop** | laptop: UID box + number pad on the Checkpoint page (keyboard + Enter work too) | **not scanned at all** | `UID on laptop` |
| **ESP32 keypad** *(default)* | 4x4 keypad on the ESP32, then `#` | used | `Enter UID + #` |

One click switches it instantly. The choice is saved (`instance/settings.json`), so it survives restarts.
The ESP32 follows within a second, with no re-upload. `HARDWARE_KEYPAD` in `config.py` is only the
default for a fresh installation.
Fingerprint, face and QR steps work the same in both modes.
If the keypad is unplugged or faulty, also set `#define USE_KEYPAD 0` in the firmware so it is never scanned.

### Test without hardware
`config.py → SIMULATOR_ENABLED = True` → **Border Checkpoint → Test without hardware**: send UID,
correct/wrong finger, correct/fake QR (the face uses the real webcam). Set it to `False` for the final demo.

---

## 9. Security design (summary)

| Mechanism | Protects against |
|---|---|
| UID = 5 random digits (0-6) + check digit | typos, guessable IDs |
| QR = `BSS:<UID>:<HMAC-SHA256 signature>` with a secret only on the laptop | fake / home-made QR codes |
| QR version + "Re-issue QR" | lost or stolen passes |
| Fingerprint slot must equal the person's slot | someone else's finger |
| Face 1:1 threshold + 1:N "nobody matches better" | impostors, look-alikes |
| `X-Device-Key` on device API | fake keypad/QR requests from other devices on the Wi-Fi |
| Retry limits + 60 s timeouts | brute force, abandoned sessions |
| Block person, audit log with failed stage | operational control, traceability |
| Checkpoint screen shows no photo/QR; ID number masked | operator bias, data exposure |
| Fingerprint templates stay in the sensor; data stays local | biometric privacy |

---

## 10. Project structure
```
border_security_system/
├── app.py                 Flask routes: pages, web API, device API, simulator
├── gate.py                Live checkpoint state machine, timeouts, LCD text, device status
├── models.py              SQLite tables: Person, AccessLog
├── config.py              ALL settings
├── requirements.txt
├── utils/
│   ├── face_engine.py     MediaPipe Face Mesh → quality → alignment → LBPH matching
│   └── identity.py        UID (0-6 + check digit), signed QR payload, QR PNG
├── templates/             base, home, checkpoint, enroll, people, person (pass), logs, hardware, error
├── static/css/style.css   Light government theme, responsive
├── static/js/main.js      webcam, API, toast helpers
├── firmware/
│   ├── README.md          firmware documentation
│   ├── esp32_main_controller/esp32_main_controller.ino
│   └── esp32_cam_qr/esp32_cam_qr.ino
├── docs/                  SYSTEM_DESIGN, HARDWARE_CONNECTIONS, USER_GUIDE, VIVA_QA
└── instance/              (auto) border.db, faces/<UID>/, secret.key  ← back this folder up
```

## 11. Configuration (`config.py`)

| Setting | Default | Meaning |
|---|---|---|
| `PORT` | 5000 | server port (the boards learn it automatically) |
| `DISCOVERY_PORT` | 5005 | UDP port the boards use to find the laptop |
| `DEVICE_KEY` | BSS-DEVICE-2026 | must equal firmware `DEVICE_KEY` |
| `HARDWARE_KEYPAD` | True | default UID entry mode for a new install (`True` = ESP32 keypad). Normally changed with the **UID entry** button |
| `SIMULATOR_ENABLED` | True | show the test panel |
| `UID_LENGTH` | 6 | keypad digits (firmware `UID_LENGTH` too) |
| `MAX_FINGER_SLOT` | 127 | sensor slots used |
| `STEP_TIMEOUT` | 60 s | per verification step |
| `RESULT_HOLD` | 6 s | GRANTED/DENIED display time |
| `ENROLL_TIMEOUT` | 90 s | fingerprint enrollment job |
| `MAX_FINGER_TRIES` / `MAX_FACE_TRIES` | 3 / 3 | before DENIED |
| `FACE_SAMPLES` / `FACE_MIN_SAMPLES` | 5 / 3 | enrollment photos |
| `FACE_THRESHOLD` | 70 | LBPH distance. Lower = stricter. Tune using the scores shown |

## 12. API reference
**Device API** (header `X-Device-Key`):

| Method | Path | Body → Response |
|---|---|---|
| GET | `/api/device/poll?fp=1&rssi=-55` | → `{seq, step, lcd1, lcd2, job, slot}` |
| POST | `/api/device/uid` | `{"uid":"558130"}` → `{ok, msg}` |
| POST | `/api/device/finger` | `{"finger_id":3,"confidence":142}` (−1 = no match) |
| POST | `/api/device/cancel` | keypad D |
| POST | `/api/device/enroll` | `{"job":1,"status":"progress\|ok\|fail","message":"..","found_slot":0}` → `{continue}` |
| POST | `/api/device/qr` | `{"data":"BSS:558130:9F3A1C0B"}` |
| GET | `/api/device/heartbeat?dev=cam` | ESP32-CAM alive |

**Web API:** `GET /api/gate`, `POST /api/gate/face`, `POST /api/gate/reset`,
`POST /api/enroll/details`, `POST /api/enroll/<uid>/face`, `POST /api/enroll/<uid>/finger`,
`POST /api/enroll/cancel`, `POST /api/person/<uid>/status|reissue_qr|delete`, `POST /api/sim/<action>`,
`GET /qr/<uid>.png`, `GET /photo/<uid>.jpg`, `GET /logs.csv`.

## 13. Troubleshooting (top issues)

| Symptom | Fix |
|---|---|
| LCD `Finding laptop` / `Server offline` | START.bat running? same Wi-Fi? firewall allows Python on Public + Private? |
| LCD blank | contrast pot; serial `i2c`; `LCD_ADDR` 0x3F |
| `Fingerprint NOT FOUND` | swap TX/RX; 5V; common GND |
| Keys not working / wrong keys | keypad ribbon on GPIO 32,33,4,26,27,14,12,13 in that order; serial `keyraw` shows rows/columns |
| ESP32 resets when gate moves | servo on 5V rail + 470 µF, common ground |
| ESP32-CAM camera init failed | 5V 2A supply, ribbon cable, PSRAM enabled |
| QR not read | 10-20 cm, flat, steady, good light; only accepted at step 4 |
| Webcam not working | open via `http://localhost:5000`; allow camera |
| Genuine face fails / stranger passes | adjust `FACE_THRESHOLD` using the scores in Audit Logs |
| HTTP 403 in serial log | `DEVICE_KEY` mismatch |
| Sensor has old prints after DB reset | serial `fpclear` |

More: [firmware/README.md §7](../firmware/README.md) and [docs/HARDWARE_CONNECTIONS.md §7](HARDWARE_CONNECTIONS.md).

## 14. Technology stack

| Layer | Technology |
|---|---|
| Microcontrollers | ESP32 (Xtensa dual-core 240 MHz, Wi-Fi), ESP32-CAM (OV2640, PSRAM) |
| Firmware | Arduino C++, Adafruit Fingerprint, LiquidCrystal_I2C, ESP32Servo, ArduinoJson 7, ESP32QRCodeReader |
| Server | Python 3.12, Flask 3, Flask-SQLAlchemy, SQLite |
| Computer vision | Google MediaPipe Face Mesh, OpenCV LBPH (opencv-contrib) |
| Security | HMAC-SHA256 signed QR, UID check digit, device key |
| Front-end | HTML5, CSS3 (responsive), vanilla JavaScript, getUserMedia webcam |

## 15. Limitations & future scope
- LBPH face matching has **no liveness detection**. Future: blink detection with MediaPipe landmarks, deep face embeddings.
- Single gate per server. Future: multi-gate with gate IDs and a central dashboard.
- No operator login or HTTPS. Add both before deploying on a shared network.
- Future: GSM/SMS alerts on repeated denials, custom PCB + enclosure, battery backup.

---
*B.Tech ECE Final Year Project: Smart Border Security System. All data is stored locally on the operator's laptop.*
