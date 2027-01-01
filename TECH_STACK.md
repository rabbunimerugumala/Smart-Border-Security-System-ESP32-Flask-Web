# Technology Stack: What We Used and Why

**Project:** Smart Border Security System. A person crossing the border is verified with
4 factors: **UID → Fingerprint → Face → Signed QR pass**.

---

## 1. The system in one picture

```
 ESP32 (fingerprint, LCD, LEDs, buzzer, gate)  ──┐
                                                 ├── Wi-Fi (HTTP + JSON) ──►  Laptop: Flask server
 ESP32-CAM (QR scanner)                        ──┘                            • website (enroll + checkpoint)
                                                                              • face recognition (webcam)
                                                                              • SQLite database
```
**Design idea:** the ESP32 boards only read sensors and show results. **The laptop makes every
decision.** One "brain" keeps the system simple, consistent and secure.

---

## 2. Hardware

| Component | Used for | Why this one |
|---|---|---|
| **ESP32 DevKit V1** | main controller | built-in **Wi-Fi**, dual-core 240 MHz, many GPIO pins, hardware UART for the sensor, cheap. An Arduino Uno has no Wi-Fi |
| **ESP32-CAM (OV2640)** | reads the QR pass | camera + Wi-Fi on one small, low-cost board |
| **R307S fingerprint sensor** | fingerprint check | does matching **inside the sensor** (stores up to 1000 prints), simple UART, fast |
| **4x4 keypad** *(optional mode)* | type UID at the gate | simple, needs no resistors (internal pull-ups) |
| **16x2 LCD (I2C)** | tells the person what to do | only 2 wires (I2C) |
| **LEDs + buzzer** | show progress and result | clear signal without reading the screen |
| **SG90 servo** | gate barrier | opens on ACCESS GRANTED |
| **Laptop webcam** | face check | good image quality, no extra hardware cost |

---

## 3. Software

| Layer | Technology | Why we chose it |
|---|---|---|
| **Firmware** | Arduino C++ (ESP32 core) | easy to learn, large library support for all our sensors |
| **Server** | **Python + Flask** | lightweight and simple; Python has the best face-recognition libraries |
| **Database** | **SQLite** (via SQLAlchemy) | a single local file: no database server to install, enough for a check post |
| **Face detection** | **Google MediaPipe Face Mesh** | free, works **offline** on a normal laptop CPU, finds 468 face points accurately |
| **Face recognition** | **OpenCV LBPH** | fast, no GPU needed, works well once faces are aligned by MediaPipe |
| **QR pass** | `qrcode` library + **HMAC-SHA256 signature** | a fake QR (even with the right UID) is rejected |
| **Website** | HTML, CSS, JavaScript (no framework) | runs offline, fast, mobile-friendly, nothing extra to install |
| **Communication** | HTTP + JSON over Wi-Fi | built into ESP32 and Flask, easy to test and debug |

---

## 4. Important design decisions (and why)

| Decision | Reason |
|---|---|
| **Runs locally, no cloud** | works without internet; biometric data (faces, fingerprints) never leaves the laptop: privacy |
| **4 factors in a fixed order** | each factor alone can be faked; all four together are very hard to fake |
| **UID with a check digit (digits 0-6 only)** | a mistyped UID is caught immediately |
| **Signed QR codes** | only the laptop's secret key can make a valid QR. A lost pass can be re-issued (old one stops working) |
| **Face: 1-to-1 + 1-to-N check** | must match the claimed person **and** must not look more like another enrolled person |
| **Fingerprint stored in the sensor** | the database only keeps the slot number, never the fingerprint itself |
| **ESP32 polls the laptop** | simple and reliable; recovers by itself if Wi-Fi drops |
| **UID entry switch (laptop / keypad)** | one click on the website changes where the UID is typed; the ESP32 follows automatically |
| **Audit log** | every GRANTED / DENIED attempt is saved with the failed step and can be exported (CSV) |

---

## 5. Why not other options?

| Option | Why not used |
|---|---|
| Cloud hosting (e.g. Vercel) | needs internet; sends biometric data online; serverless can't keep the live gate state |
| Deep-learning face models (e.g. FaceNet) | need a GPU / heavy downloads; MediaPipe + LBPH is enough for a cooperative person at a gate |
| MySQL / MongoDB | need a separate database server; SQLite is simpler for one check post |
| Arduino Uno | no Wi-Fi, too little memory |
| React / Angular | needs build tools; plain HTML/JS is enough and works offline |

---

## 6. Limitations & future scope
- No liveness check yet: a printed photo might pass the face step. Fingerprint, UID and signed QR are still required. Future: blink detection with MediaPipe.
- One gate per laptop. Future: multiple gates with a central server.
- Future: operator login, HTTPS, SMS alert on repeated denials, custom PCB.

---

**In one line:** *ESP32 hardware collects the inputs, a local Python/Flask server decides, MediaPipe +
OpenCV check the face, and a signed QR plus fingerprint make the identity hard to fake, all running
offline on one laptop.*
