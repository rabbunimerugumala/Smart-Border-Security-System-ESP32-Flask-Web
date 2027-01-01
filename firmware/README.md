# Firmware Guide: ESP32 Main Controller + ESP32-CAM

This folder contains the two Arduino sketches that form the hardware half of the
Smart Border Security System.

| Sketch | Board | Job |
|---|---|---|
| `esp32_main_controller/esp32_main_controller.ino` | ESP32 DevKit V1 (30-pin) | Keypad (UID), R307S fingerprint, 16x2 LCD, 3 LEDs (2 green + 1 red, no resistors), buzzer, servo gate, fingerprint enrollment |
| `esp32_cam_qr/esp32_cam_qr.ino` | AI-Thinker ESP32-CAM | Reads the QR pass (step 4) and sends it to the laptop |

Both boards talk to the Flask server on the laptop over Wi-Fi using HTTP + JSON.
**The laptop decides everything.** The boards are "thin clients": they read sensors, send results,
and show what the server tells them. This keeps the firmware small and the logic in one place.

```
               Wi-Fi (same 2.4 GHz network / phone hotspot)
   ┌──────────────────────┐        HTTP JSON        ┌───────────────────────────┐
   │ ESP32 Main Controller │ ─── poll every 300ms ─► │                           │
   │ keypad, R307S, LCD,   │ ◄── state + LCD text ── │   Laptop: Flask app.py    │
   │ LEDs, buzzer, servo   │ ─── uid / finger ─────► │   (state machine, DB,     │
   └──────────────────────┘                         │    face recognition)      │
   ┌──────────────────────┐                         │                           │
   │ ESP32-CAM             │ ─── qr data ──────────► │                           │
   │ (QR scanner)          │ ─── heartbeat 10s ────► │                           │
   └──────────────────────┘                         └───────────────────────────┘
```

---

## 1. Arduino IDE setup (one time)

1. Install **Arduino IDE 2.x**.
2. *File → Preferences → Additional boards manager URLs* (only if ESP32 is not listed):
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
3. *Boards Manager* → install **esp32 by Espressif Systems**.
   Tested: both sketches compile on core **4.0.0**. If `ESP32QRCodeReader` errors on another
   version, use core **2.0.17**.
4. *Library Manager* → install:

| Library | Author | Used by | Tested version |
|---|---|---|---|
| Adafruit Fingerprint Sensor Library | Adafruit | main | 2.1.4 |
| LiquidCrystal I2C | Frank de Brabander | main | 2.0.0 |
| ESP32Servo | Kevin Harrington | main | 3.2.1 |
| ArduinoJson | Benoit Blanchon | both | **7.x** (7.4.3) |
| ESP32QRCodeReader | alvarowolfx | CAM | 1.1.0 |

`WiFi.h` and `HTTPClient.h` come with the ESP32 core. **No Keypad library is needed.** The main sketch scans
the keypad itself (see §3.4 for why).

---

## 2. Settings you must edit (both sketches)

```cpp
const char* WIFI_SSID  = "YOUR_WIFI_NAME";            // 2.4 GHz only
const char* WIFI_PASS  = "YOUR_WIFI_PASSWORD";
const char* SERVER_URL = "";                          // "" = find the laptop automatically
const char* DEVICE_KEY = "BSS-DEVICE-2026";           // = DEVICE_KEY in config.py
```
- `SERVER_URL`: **leave it empty.** At start-up the board broadcasts `BSS?<random>` on UDP port
  5005; `app.py` answers `BSS!<port>!<HMAC-SHA256(DEVICE_KEY, "BSS-DISCOVERY:random:laptop-ip:port")>`. The board accepts
  only a correctly signed answer whose signed IP is the sender's IP, then uses `http://<sender-ip>:<port>`. After 3 failed requests
  in a row (laptop IP changed) it searches again. Serial shows `[NET] laptop found: ...`.
  A fixed value such as `"http://192.168.1.20:5000"` turns the search off.
- `DEVICE_KEY`: the server rejects any request without this header value (HTTP 403). It also
  signs the discovery answer, so a wrong key shows `answer with wrong signature ignored`.

Main controller only:
```cpp
const uint8_t LCD_ADDR     = 0x27;   // 0x3F on some backpacks (use serial command "i2c")
const uint8_t UID_LENGTH   = 6;      // must equal UID_LENGTH in config.py
const int     SERVO_CLOSED = 0;      // gate closed angle
const int     SERVO_OPEN   = 90;     // gate open angle
const uint32_t GATE_OPEN_MS = 5000;  // how long the gate stays open
const uint32_t POLL_MS      = 300;   // how often the server is polled
#define USE_KEYPAD 1                // 0 = keypad never scanned (unplugged / faulty keypad)
```

---

## 3. Main controller (`esp32_main_controller.ino`)

### 3.1 Pin map (ESP32 DevKit V1, 30-pin)

| Function | GPIO | Direction | Why this pin |
|---|---|---|---|
| R307S TX → ESP RX | 35 | in | UART2 RX only receives, so an input-only pin is fine |
| R307S RX ← ESP TX | 17 | out | UART2 TX |
| LCD SDA | 21 | I2C | default I2C pins |
| LCD SCL | 22 | I2C | default I2C pins |
| Keypad R1, R2, R3, R4 | 32, 33, 4, 26 | in, **internal pull-up** | no external resistors needed |
| Keypad C1, C2, C3, C4 | 27, 14, 12, 13 | out (open-drain style) | the 8 keypad pins sit side by side on the left header → straight ribbon |
| LED Green STEP | 23 | out (low drive, no resistor) | flashes 1.2 s + beep for every passed step |
| LED Green GRANTED | 2 | out (low drive, no resistor) | strapping pin but LOW at boot is correct (LED to GND keeps it LOW) |
| LED Red DENIED | 15 | out (low drive, no resistor) | strapping pin; the LED keeps it LOW at boot (only silences the boot log) |
| Buzzer (direct, + to pin) | 5 | out (full drive) | strapping pin, harmless here (may chirp once at boot) |
| Servo signal | 16 | out (PWM via LEDC) | free |

**Pins not used:** GPIO0 (BOOT button), GPIO1/3 (USB serial), GPIO6-11 (internal flash); 18, 19, 25, 34, 36, 39 are free.
GPIO12 is a keypad column: it floats LOW at power-on, which the boot needs, so **don't hold a key while powering on**.

### 3.2 Program structure
```
setup()
 ├─ LEDs/buzzer as outputs, keypad pins as inputs
 ├─ I2C + LCD init  → "Border Security / Booting..."
 ├─ Servo attach (50 Hz, 500-2400 µs) → closed
 ├─ UART2 57600 → finger.verifyPassword() → fpOk
 ├─ selfTest(): every LED once, beep, servo open/close
 └─ connectWifi(15 s)   (keeps retrying in loop if it fails)

loop()  (never blocks for long)
 ├─ Wi-Fi watchdog: reconnect every 5 s if lost
 ├─ readKey() → handleKey()
 ├─ every 300 ms: poll()  → GET /api/device/poll
 │     └─ if seq changed → onStateChange(): LEDs, beeps, gate
 │     └─ if step == ENROLL and new job → runEnrollment()
 ├─ if step == WAITING_FINGER → checkFinger()
 ├─ close gate when its 5 s timer ends
 ├─ red LED slow blink if server unreachable; finger LED blinks in ENROLL
 ├─ render(): draw the right text on the LCD
 └─ handleSerial(): debug commands
```

### 3.3 How state syncing works
`kp` tells the board whether to use its keypad for the UID. It follows the **UID entry** button on
the website: `0` = Laptop (the keypad task **stops scanning**, so a faulty keypad can't
produce ghost keys), `1` = ESP32 keypad (default). The board starts with the keypad off and turns it on only when
the laptop sends `kp = 1`. Switching needs no re-upload. Serial shows `[KEYPAD] ON` / `[KEYPAD] OFF`.
`keyraw` still tests the keypad wiring in both modes; `key` needs the ESP32 keypad mode.

The server returns:
```json
{"seq": 12, "step": "WAITING_FINGER", "lcd1": "Hi Rajesh", "lcd2": "Place finger", "kp": 1, "job": 0, "slot": 0}
```
- `seq` increases on **every** change on the server. The ESP32 only reacts when `seq` changes,
  so a beep or gate opening never happens twice.
- `lcd1` / `lcd2` are already ≤16 characters. The server decides the text, so changing a message
  never needs a re-flash.
- `job` / `slot` are non-zero only during fingerprint enrollment.

### 3.4 Keypad scanner
Rows are on GPIO 32/33/25/26 with the ESP32's **internal pull-ups**, so the keypad needs **only its
8 ribbon wires, no resistors**. Columns are on GPIO 27/14/12/13. The sketch scans it itself
(no `Keypad` library, which drives columns push-pull: two keys pressed together would short two outputs):
1. keeps all columns as **INPUT (high-impedance)**,
2. switches **one** column to OUTPUT LOW, waits 30 µs, reads the 4 rows (LOW = pressed), releases the column,
3. accepts a key only after it is stable for **3 scans × 10 ms** (debounce), and reports it once per press.

**The scanning runs in its own FreeRTOS task** (every 10 ms) and puts keys in a queue. Before this,
the keypad was only checked between Wi-Fi requests, so a quick tap during an HTTP call was lost.
Keys pressed while the board is busy (e.g. during fingerprint enrollment) are discarded when the
state changes, so stale digits never appear.

You can type a UID whenever no check is running: idle, during the 6 s GRANTED/DENIED screen
(the next person can start immediately), and even while the LCD says "Server offline".

> ⚠️ **Old wiring (rows on GPIO 36/39/34/35) does not work without 10 kΩ resistors.** Those pins have
> no internal pull-ups. Move the ribbon to the new pins.

| Key | Action |
|---|---|
| 0-6 | type UID (max 6 digits, shown on LCD as `UID: 1234_`); UIDs use only 0-6 |
| `*` | backspace |
| `A` | clear |
| 7 8 9 C | not used (keypad row 3 is switched off in the code) |
| `#` | submit UID (must be exactly 6 digits) |
| `D` | cancel the current check (any step) |
| `A`, `B` | unused |

### 3.5 Fingerprint (verification)
While `step == WAITING_FINGER`, every 120 ms:
1. `getImage()`: no finger → return immediately (non-blocking).
2. `image2Tz()`: unclear image → "Image unclear / Place again" (not counted as a try).
3. `fingerFastSearch()`: finds the matching template slot, or NOTFOUND (sent as `-1`).
4. `POST /api/device/finger {"finger_id": slot, "confidence": n}`.
5. The server compares the slot with the person's slot. Wrong finger → retry (3 tries max).
6. Waits until the finger is lifted, so one touch is never sent twice.

### 3.6 Fingerprint enrollment (started from the website)
```
Website "Start fingerprint enrollment" ─► server step = ENROLL, job = N, slot = S
ESP32 poll sees new job ─► runEnrollment(N, S):
   LCD "Place finger"   → report progress → wait ≤20 s → image2Tz(1)
   Duplicate check: fingerFastSearch(); found in another slot X?
        report found_slot = X → server checks DB:
           X belongs to another person → stop ("Already enrolled")
           X is unused (old leftover)  → continue
   LCD "Remove finger"  → wait until lifted (≤10 s)
   LCD "Place again"    → wait ≤20 s → image2Tz(2)
   createModel()  (both images must match: else "Prints mismatch")
   storeModel(S)  → report "ok" → LCD "Enrolled OK!", 2 beeps
```
Every progress report returns `{"continue": true/false}`. If the operator presses **Cancel** on the
website, the next report returns `false` and the ESP32 stops. Every wait has a timeout, so nothing hangs.

### 3.7 Outputs: what the person sees and hears
**LEDs (3, no resistors):**

| LED | Pin | What it does |
|---|---|---|
| STEP green | 23 | flashes 1.2 s + beep each time a step passes (UID, finger, face, QR); blinks = place finger / enrolling |
| GRANTED green | 2 | ON = ACCESS GRANTED (gate opens) |
| DENIED red | 15 | ON = a step failed / ACCESS DENIED; short flash = finger not matched; slow blink = server unreachable |

**Buzzer:**

| Sound | Meaning |
|---|---|
| tiny click | key pressed |
| 1 beep + STEP green flash | a step passed (UID, finger, face, QR) |
| 2 quick beeps | finger not matched (try again) |
| 2 beeps | ACCESS GRANTED (gate opens) / enrollment saved |
| 3 long beeps | ACCESS DENIED / enrollment failed |

**LCD messages:**

| Line 1 | Line 2 | Meaning |
|---|---|---|
| Border CheckPost | Enter UID + # | idle, waiting for a person |
| Enter UID + # | UID: 12345_ | typing |
| Checking UID... | 123455 | sent to server |
| Hi Rajesh | Place finger | step 2 |
| Reading finger | Please wait | sensor working |
| Not matched | Retry (2 left) | wrong finger |
| Finger OK | Face: see laptop | step 3 (laptop webcam) |
| Face OK | Show QR to cam | step 4 (ESP32-CAM) |
| ACCESS GRANTED | <name> | gate open 5 s |
| ACCESS DENIED | <reason> | e.g. Invalid UID, Finger mismatch, Face mismatch, QR not valid, Fingerprint time(out) |
| Enroll slot 3 | Place finger / Place again | enrollment |
| Remove finger | | enrollment |
| Enrolled OK! | Slot 3 | enrollment done |
| Connecting WiFi | <ssid> | boot |
| WiFi lost | Reconnecting... | Wi-Fi dropped |
| Server offline | Check laptop/IP | app.py not reachable |

### 3.8 Timeouts and timings

| What | Value | Where |
|---|---|---|
| Server poll | 300 ms | `POLL_MS` |
| HTTP connect / response timeout | 1.5 s / 3 s | `apiCall()` |
| Gate open time | 5 s | `GATE_OPEN_MS` |
| Wait for finger during enrollment | 20 s | `runEnrollment()` |
| Wait for finger removal | 10 s enroll / 3 s verify | |
| Wi-Fi reconnect attempt | every 5 s | `loop()` |
| Each verification step (server) | 60 s | `config.STEP_TIMEOUT` |
| GRANTED/DENIED shown | 6 s | `config.RESULT_HOLD` |
| Enrollment job (server) | 90 s without progress | `config.ENROLL_TIMEOUT` |

### 3.9 Serial debug commands (115200 baud, "Newline" line ending)

| Command | Output |
|---|---|
| `help` | list of commands |
| `status` | Wi-Fi state, IP, RSSI, server reachable, current step, sensor found |
| `test` | lights each LED, beeps, moves servo |
| `i2c` | lists I2C addresses (LCD = 0x27 or 0x3F) |
| `fp` | sensor found? + number of stored templates |
| `fpclear` | **erases all fingerprints** in the sensor |
| `key` | prints every key pressed for 10 s |
| `keyraw` | keypad wiring check: idle row levels (must be `1111`) and the row/column of every press |
| `pin 4` | reads one pin alone (4 = keypad R3 with its wire unplugged, or 34, 36, 39): `HIGH` = pin OK, `LOW` = pulled to GND |

Normal log lines: `[STATE] IDLE -> WAITING_FINGER`, `[KEY] 5`, `[FP] search -> slot 3, confidence 142`,
`[ENROLL] stored in slot 3`, `[GATE] open`, `[HTTP] ... failed: connection refused`.

---

## 4. ESP32-CAM (`esp32_cam_qr.ino`)

### 4.1 What it does
```
setup: PSRAM check → Wi-Fi → camera setup → sensor tuning → QR decoder task on core 1
loop : receiveQrCode(100 ms)
         valid QR?  same text within 4 s? → skip (stops repeated sends)
                    else POST /api/device/qr {"data": "<text>"}
       every 10 s: GET /api/device/heartbeat (Hardware page shows ONLINE)
       Wi-Fi lost → reconnect every 5 s
```
The CAM does **not** know the checkpoint state. It sends everything it reads. The server accepts the QR
only at step 4 (`WAITING_QR`) and answers **409 "Not expected now"** at other times. Showing a QR
early therefore does nothing harmful.

### 4.2 QR format
`BSS:<UID>:<SIGNATURE>`, e.g. `BSS:558130:9F3A1C0B`
- uses only QR **alphanumeric** characters → **Version 1** (21×21 modules), easiest for the OV2640 to decode
- signature = first 8 hex chars of HMAC-SHA256(secret, "UID:qr_version"), checked on the laptop

### 4.3 Camera settings (tested)
QVGA 320×240, contrast +2, sharpness +2, brightness +2, saturation −2 (QR is black/white),
vertical flip on, horizontal mirror on for **OV2640** / off for **OV3660** (auto-detected by sensor PID).
If QRs are "seen but not decoded", try toggling `set_hmirror`.

### 4.4 Status LED (GPIO33, active LOW)

| LED | Meaning |
|---|---|
| slow blink | connecting / no Wi-Fi |
| fast blink forever | PSRAM missing or camera init failed (see Serial) |
| solid ON | ready, scanning |
| quick flicker | QR just sent |

The large white flash LED (GPIO4) is kept **off**. It causes glare on glossy printed passes.

### 4.5 Board settings & upload

| Setting | Value |
|---|---|
| Board | AI Thinker ESP32-CAM |
| PSRAM | Enabled |
| Partition scheme | Huge APP (3MB No OTA / 1MB SPIFFS) |
| Upload speed | 115200 |

Upload with FTDI: 5V→5V, GND→GND, FTDI TX→U0R, FTDI RX→U0T, **GPIO0→GND**, press RST, upload,
remove GPIO0→GND, press RST. With the ESP32-CAM-MB USB board: plug in and upload.

### 4.6 Serial output examples
```
[WIFI] connected, IP 192.168.1.71
[CAM] sensor PID 0x26
Ready. Hold the QR pass 10-20 cm from the camera.
[QR] decoded: BSS:558130:9F3A1C0B
[QR] sent -> HTTP 200  {"msg":"Access granted","ok":true}
[QR] ignored: checkpoint is not at the QR step        (HTTP 409)
[QR] DEVICE_KEY does not match config.py              (HTTP 403)
```

---

## 5. Device API used by the firmware
Header on every request: `X-Device-Key: BSS-DEVICE-2026`

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/device/poll?fp=1&rssi=-60` | – | `{seq, step, lcd1, lcd2, job, slot}` |
| POST | `/api/device/uid` | `{"uid":"558130"}` | `{ok, msg}` |
| POST | `/api/device/finger` | `{"finger_id":3,"confidence":142}` | `{ok, msg}` (409 if not at step 2) |
| POST | `/api/device/cancel` | `{}` | `{ok}` |
| POST | `/api/device/enroll` | `{"job":4,"status":"progress","message":"Remove finger","found_slot":0}` | `{continue, msg}` |
| POST | `/api/device/qr` | `{"data":"BSS:558130:9F3A1C0B"}` | `{ok, msg}` (409 if not at step 4) |
| GET | `/api/device/heartbeat?dev=cam&rssi=-58` | – | `{ok}` |

You can test the server without any board using curl:
```bash
curl -H "X-Device-Key: BSS-DEVICE-2026" http://localhost:5000/api/device/poll
curl -X POST -H "X-Device-Key: BSS-DEVICE-2026" -H "Content-Type: application/json" \
     -d "{\"uid\":\"558130\"}" http://localhost:5000/api/device/uid
```

---

## 6. Bring-up checklist
1. `python app.py` is running → website **Hardware** page open.
2. Flash the main controller, open Serial Monitor (115200).
   - `[FP] R307S detected`. If not: swap TX/RX, check 5V.
   - LCD shows text. If not: turn the contrast pot, run `i2c`, set `LCD_ADDR`.
   - `[WIFI] connected` → Hardware page: **ESP32 controller ONLINE**.
3. `test` → each LED, buzzer and servo work.
4. `keyraw` → idle rows read `1111`; then `key` → every key prints the right character
   (wrong ones = ribbon reversed or shifted).
5. Flash the ESP32-CAM → Hardware page: **ESP32-CAM ONLINE** within 10 s.
6. Starting with a new database? Type `fpclear` once.
7. Enroll a person on the website, then do a full crossing.

## 7. Firmware troubleshooting

| Problem | Fix |
|---|---|
| Compile: `JsonDocument` not found | ArduinoJson must be **v7** |
| Compile: ESP32QRCodeReader errors | change ESP32 core version (2.0.17) |
| Upload: `Failed to connect` (DevKit) | hold **BOOT** while "Connecting..." appears |
| Upload: ESP32-CAM | GPIO0 must be on GND during upload, then removed |
| Boot loop / brown-out detector | weak USB/supply. Use 5V 2A; servo not on the ESP32 3V3 |
| LCD shows blocks only | contrast pot; wrong address |
| No keys work at all | ribbon on wrong pins; run `keyraw`: rows must read `1111` when idle |
| Keys give the wrong digit | ribbon reversed (some keypads are C4..C1 R4..R1): flip the 8 wires or swap `ROW_PINS`/`COL_PINS` |
| A whole keypad row/column dead | that wire / pin; `keyraw` shows which R/C never appears |
| One row reads `0` in `keyraw` (e.g. `1101`) | that row's wire touches GND or is loose. The scanner skips a stuck row so the other keys still work. Unplug it and run `pin 4`: `HIGH` = board OK, fix the wire |
| Keypad test sketch | `firmware/keypad_test/keypad_test.ino`: keypad only, prints keys on Serial and shows a live 4x4 web page |
| Board won't boot while a key is held | GPIO12 is a boot pin; release keys at power-on |
| Fingerprint always "Not matched" | finger was never enrolled in **this** sensor; re-enroll from website |
| `Server offline` on LCD | IP wrong, firewall, different network, app.py not running |
| HTTP 403 | `DEVICE_KEY` mismatch |
| Servo jitters | separate 5V, 470 µF capacitor, common GND |
