# Viva / Presentation Preparation

Short, accurate answers to the questions examiners usually ask about this project.

---

## A. Project overview
**Q1. What is your project?**
An IoT-based border check post that verifies a person with four factors in order: a UID typed on a
keypad, a fingerprint (R307S), face recognition (laptop webcam with Google MediaPipe) and a signed QR
pass read by an ESP32-CAM. If all four belong to the same enrolled person, a servo gate opens. Every
attempt is logged.

**Q2. Why four factors?**
Each factor alone can be defeated: a UID can be told to someone, a card can be stolen, a face can be
photographed. Combining knowledge (UID), possession (QR pass) and two biometrics (finger, face)
means an attacker must defeat all of them at the same time.

**Q3. Block diagram in one sentence?**
Keypad + fingerprint + LCD + LEDs + buzzer + servo on an ESP32, a QR camera on an ESP32-CAM, both
talking over Wi-Fi (HTTP/JSON) to a Flask server on a laptop that holds the database, does face
recognition and makes every decision.

**Q4. Why is the laptop the "brain" and not the ESP32?**
Face recognition needs far more CPU/RAM than an ESP32 has. Keeping all logic and the secret key on
one machine gives a single source of truth, and messages or rules change without re-flashing. The
ESP32s are thin clients.

## B. Hardware
**Q5. Why ESP32 and not Arduino Uno?**
Built-in Wi-Fi, dual-core 240 MHz, 520 KB RAM, 3 hardware UARTs (one used for the fingerprint sensor),
many GPIOs, and a low price. An Uno has no Wi-Fi and only one UART.

**Q6. How does the R307S work?**
It is an optical sensor with its own DSP. It captures the image, extracts minutiae (ridge endings
and bifurcations) into a template, and stores up to 1000 templates in its own flash. It talks UART at
57600 baud. The ESP32 asks it to capture, convert (`image2Tz`) and search (`fingerFastSearch`). The
sensor returns the matching slot number and a confidence score. Fingerprint images never leave the sensor.

**Q7. How is a fingerprint enrolled?**
Two captures of the same finger → `createModel` merges them into one template → `storeModel(slot)`.
Before storing, we search the sensor to make sure that finger is not already enrolled for someone else.

**Q8. How does the keypad work?**
A 4×4 matrix: 4 row wires and 4 column wires, a key connects one row to one column. The firmware pulls
one column LOW at a time and reads the 4 rows. A LOW row means that key is pressed. 8 pins give 16 keys.
Debounced by requiring 3 identical scans 10 ms apart. Scanning runs in its own FreeRTOS task, so
no key press is lost while the main loop waits for a Wi-Fi/HTTP reply.

**Q9. Why are there no pull-up resistors on the keypad?**
The rows are on GPIO 32/33/25/26 and the firmware enables the ESP32's internal pull-ups (~45 kΩ).
An idle row reads HIGH, and a pressed key pulls it LOW through the active column. We first put the rows
on GPIO 34/35/36/39, but those are input-only pins without internal pull-ups. The inputs floated and
the keypad did not work, so we moved the rows and gave the fingerprint sensor's RX line (an
input) the input-only GPIO35.

**Q10. Which pins did you avoid and why?**
GPIO 0, 2, 5, 12, 15 are boot-strapping pins (their level at reset selects boot mode / flash voltage).
GPIO0 (BOOT button) is unused. The others are used only where the boot level stays correct: GPIO2 and
GPIO15 drive LEDs (pulled LOW), GPIO5 drives the buzzer, and GPIO12 is a keypad column
that floats LOW at power-on (so don't hold a key while switching on). GPIO1/3 (USB serial) and
6-11 (internal flash) are never used.
GPIO 1/3 are USB serial, 6-11 are connected to internal flash.

**Q11. How is the LCD connected with only 2 wires?**
Through a PCF8574 I2C I/O-expander backpack. SDA (GPIO21) and SCL (GPIO22) carry serial data; the
PCF8574 drives the LCD's parallel pins. Address 0x27 or 0x3F.

**Q12. How is the servo controlled?**
PWM at 50 Hz. A 0.5 ms pulse ≈ 0°, a 2.4 ms pulse ≈ 180°. The ESP32's LEDC hardware PWM generates it
(ESP32Servo library). 0° = closed, 90° = open for 5 s.

**Q13. Why no transistor for the buzzer?**
An active buzzer draws only ~20-30 mA and beeps at 3.3V. The firmware sets GPIO5 to the strongest drive
level (`GPIO_DRIVE_CAP_3`, up to ~40 mA), so the pin drives it directly: + to GPIO5, − to GND.

**Q14. Power design?**
5V 2A adapter → 5V rail for ESP32 (VIN), sensor, LCD, servo. Separate 5V supply for the
ESP32-CAM. Common ground. 470 µF on the servo and 100 µF on the ESP32-CAM absorb current spikes that
otherwise cause brown-out resets. Peak main-rail current ≈ 1.2 A.

**Q15. LED current without a resistor?**
The firmware calls `gpio_set_drive_capability(pin, GPIO_DRIVE_CAP_1)` on the LED pins. This weakens the
pin's output driver, so it limits the current itself (about 5-10 mA), safe for the LED and the pin.
A 220 Ω resistor ((3.3 − 2) / 220 ≈ 6 mA) can still be added, but it is not needed.

## C. Software & communication
**Q16. How do the ESP32 and laptop communicate?**
HTTP over Wi-Fi with JSON bodies. The main ESP32 polls `GET /api/device/poll` every 300 ms and gets
the current step and the LCD text. It sends events with POST (`/uid`, `/finger`, `/enroll`). The
ESP32-CAM POSTs decoded QR text to `/api/device/qr` and sends a heartbeat every 10 s.

**Q17. Why polling and not the server pushing to the ESP32?**
Polling needs no server running on the ESP32, works through Wi-Fi reconnects, and is simple to debug.
300 ms is fast enough to feel instant. A `seq` counter makes the ESP32 react only when something
changed.

**Q18. How do you stop someone on the same Wi-Fi from faking the keypad or QR?**
Every device request must carry an `X-Device-Key` header that matches `config.py`. Otherwise the
server answers 403 and logs it. (For production: HTTPS + per-device keys.)

**Q19. What is the state machine?**
`IDLE → WAITING_FINGER → WAITING_FACE → WAITING_QR → GRANTED`. Any failure → `DENIED`. Each waiting
step has a 60 s timeout. Results are shown for 6 s, then back to IDLE. A separate `ENROLL` state is
used for fingerprint enrollment.

**Q20. Which database and what is stored?**
SQLite (local file). Table `persons`: details, UID, fingerprint slot number, status, QR version.
Table `access_logs`: every GRANTED/DENIED with failed stage and face score. Fingerprint templates stay
inside the sensor. Face samples are small grey crops in a local folder.

**Q21. Technologies used?**
Python, Flask, Flask-SQLAlchemy, SQLite, OpenCV (contrib), Google MediaPipe, qrcode; HTML/CSS/JS
front-end; Arduino C++ on ESP32 with Adafruit Fingerprint, LiquidCrystal_I2C, ESP32Servo, ArduinoJson,
ESP32QRCodeReader.

## D. Face recognition
**Q22. How does face recognition work here?**
1) MediaPipe Face Mesh finds 468 facial landmarks. 2) Quality checks: one face, close, frontal,
bright. 3) Alignment using the eye landmarks (rotate, scale, crop 160×160), then CLAHE contrast
normalisation. 4) LBPH compares local texture patterns. 5) The distance to the claimed person must be
below a threshold (70), **and** no other enrolled person may match better (1:N check).

**Q23. What is LBPH?**
Local Binary Patterns Histograms. For every pixel, compare it with its 8 neighbours → an 8-bit
pattern. Divide the face into an 8×8 grid and build a histogram of patterns per cell. The
concatenated histograms describe the face. Two faces are compared with a chi-square histogram
distance. It is fast, works on CPU and is fairly robust to lighting.

**Q24. Why MediaPipe?**
Free, open-source from Google, runs offline in real time on a CPU, and gives accurate landmarks.
We use those landmarks for alignment and quality checks, which greatly improve LBPH accuracy.

**Q25. Accuracy / limitations?**
Good for a cooperative person in controlled light. LBPH is less accurate than deep-learning
embeddings and there is no liveness test, so a printed photo might pass the face step. That person
would still need the correct fingerprint, UID and signed QR. Future work: blink-based liveness from
Face Mesh, or a deep face-embedding model.

**Q26. How did you choose the threshold?**
70 is a starting value (in our software test, frames of the same person scored about 22). Every check
shows and logs the score, so the threshold is tuned on real users: note the scores of genuine users and
of other people, and set the threshold between them (raise it if genuine users fail, lower it if strangers pass).

## E. Security design
**Q27. How is the UID generated?**
5 cryptographically random digits + 1 check digit, using only the digits 0-6 (so keys 7, 8, 9 are
never needed). The check digit is a weighted sum mod 7; it catches every single-digit typing mistake
and every swap of two neighbouring digits immediately. Random UIDs cannot be guessed from personal data.

**Q28. Why is your QR more secure than a normal QR?**
It contains `BSS:<UID>:<signature>`, where the signature is an HMAC-SHA256 of the UID and pass version
made with a secret key that exists only on the laptop. Anyone can make a QR containing a UID, but
without the key they cannot produce the right signature, so it is rejected. Re-issuing a pass bumps the
version, so lost passes stop working.

**Q29. What happens if someone uses another person's QR?**
The QR's UID must equal the UID typed at step 1, and by then the fingerprint and face have already
been matched to that UID. A stolen pass is useless without the owner's finger and face.

**Q30. What is logged?**
Every attempt: time, UID, name, GRANTED/DENIED, failed stage (UID/Fingerprint/Face/QR), reason, face
score. Exportable as CSV. Blocking a person takes effect immediately.

## F. Testing
**Q31. How did you test it?**
- Unit/flow test with Flask's test client: enrollment, correct flow → GRANTED, wrong finger retries,
  forged QR, invalid/blocked/incomplete UIDs, bad device key.
- Built-in **simulator** to test the software without hardware.
- Firmware self-tests over Serial (`test`, `i2c`, `fp`, `key`, `keyraw`, `status`).
- Website checked at desktop and 390 px phone width (no horizontal scrolling).

**Q32. Challenges faced?**
GPIO conflicts (servo and keypad on the same pin) and a dead keypad (rows on input-only pins without
pull-ups) were solved with a new pin map using internal pull-ups. Lost key presses during Wi-Fi
requests were solved with a dedicated keypad task.
Brown-out resets from the servo were solved with a separate rail and capacitors. ESP32-CAM QR decoding
reliability was improved with QVGA, contrast/sharpness tuning, the correct flip/mirror per sensor and
Version-1 alphanumeric QR codes. Blocking firmware loops were replaced with timeouts.

## G. Future scope
- Liveness detection (blink / head movement) for the face step.
- Deep-learning face embeddings for higher accuracy.
- HTTPS + operator login + role-based access.
- Multiple gates with a central server; GSM/SMS alerts on repeated denials.
- Integration with national ID databases (Aadhaar e-KYC) under proper authorisation.
- Custom PCB and enclosure, battery backup.
