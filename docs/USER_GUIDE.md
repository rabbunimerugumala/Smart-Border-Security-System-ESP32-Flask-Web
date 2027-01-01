# User Guide: Operating the Border Check Post

For the **operator** at the laptop and the **person** crossing. No programming knowledge needed.

---

## 1. Daily start-up (2 minutes)
1. Switch on the 5V supplies (main board and ESP32-CAM).
2. On the laptop, open a terminal in the project folder:
   ```bat
   venv\Scripts\activate
   python app.py
   ```
3. Open **http://localhost:5000** in Chrome/Edge **on the laptop** (the webcam only works there).
4. Look at the status chips on the **Home** page:
   - 🟢 ESP32 Controller 🟢 Fingerprint Sensor 🟢 ESP32-CAM (QR) → ready
   - any 🔴 → open **Hardware** page (see §6)
5. The LCD shows `Border CheckPost / Enter UID + #`.

## 2. Website pages

| Menu | Use it for |
|---|---|
| **Home** | today's numbers (enrolled, active, pending, granted, denied), hardware status, recent activity |
| **Border Checkpoint** | live screen during a crossing. Keep this open on the laptop |
| **New Enrollment** | register a new person |
| **Enrolled People** | search, open a person's pass, block/unblock, re-enroll, delete |
| **Audit Logs** | every attempt with result, failed stage, face score; **Export CSV** |
| **Hardware** | board status, IP, Wi-Fi signal, live device log, wiring summary |

---

## 3. Enrolling a new person
Open **New Enrollment**. The top bar shows 4 steps.

### Step 1: Personal details
Fill in full name (as on ID), gender, date of birth, nationality, category, ID document type and number
(required), mobile (10 digits) and address → **Save & continue**.
- The system creates a **6-digit UID** automatically and reserves a fingerprint slot.
- The same ID document cannot be enrolled twice.

### Step 2: Face capture
1. The camera starts. Ask the person to sit **in front of the laptop**, remove cap/sunglasses,
   look straight, face inside the oval, good light from the front.
2. Click **Capture face** → countdown 3-2-1 → 5 photos are taken.
3. Each photo is checked by MediaPipe. You'll see "5 face samples saved" and the pass photo.
   If it says *No face / Move closer / Too dark / Look straight*, fix it and click **Retake**.
4. **Continue**.

### Step 3: Fingerprint
1. Click **Start fingerprint enrollment**. The website shows the slot number.
2. Follow the **LCD** at the gate:
   | LCD | Person does |
   |---|---|
   | `Place finger` | press the right index finger flat on the glass |
   | `Remove finger` | lift it |
   | `Place again` | press the **same** finger again |
   | `Enrolled OK!` | done (2 beeps) |
3. The website changes to **Fingerprint saved** → **Continue**.
- *"Prints mismatch"*: the two touches were different. Start again.
- *"Already enrolled for X"*: this finger belongs to another enrolled person.
- *Cancel* stops the process at any time.

### Step 4: UID & QR pass
- The UID is shown in large digits. **Tell the person to remember it.**
- **Open digital pass / Print**: printable pass card with photo, details and QR.
- **Download QR**: PNG for the person's phone.
- Status becomes **ACTIVE** automatically. The person can now cross.

> Incomplete enrollments stay **PENDING** (shown in amber). Finish them later:
> Enrolled People → Open → *Complete enrollment*.

---

## 4. Checking a person at the border
> **Where is the UID typed?** Use the **UID entry** button at the top of the Border Checkpoint page.
> **Laptop**: type it in the **Step 1 · Enter UID** box (number pad or keyboard, then *Verify UID*).
> **ESP32 keypad** (default): the person types it on the keypad and presses `#`. The switch is instant and saved.
Keep **Border Checkpoint** open on the laptop. The big banner and the 4 step boxes show progress live.

| Step | Person does | Laptop shows | Gate shows |
|---|---|---|---|
| 1 UID | types UID on keypad, presses **#** (`*` = backspace) | name, DOB, nationality, ID type (masked number). **No photo/QR** | LCD `Hi <name> / Place finger`, STEP green flash + beep |
| 2 Finger | places enrolled finger | "Step 2 · Fingerprint", tries left | STEP green flash + beep on success |
| 3 Face | looks at laptop camera | auto countdown 3-2-1 → "Face matched", score | LCD `Face: see laptop`, STEP green flash + beep |
| 4 QR | shows QR pass to ESP32-CAM | "Step 4 · QR pass" | LCD `Show QR to cam` |
| ✔ | walks through | green **ACCESS GRANTED** | STEP green flash, then GRANTED green, 2 long beeps, gate opens 5 s |

**If something fails** → red **ACCESS DENIED** with the reason and the failed stage, 3 beeps, and
the attempt is saved in Audit Logs. After 6 s the gate is ready for the next person.

Rules:
- Each step must be done within **60 seconds**.
- Fingerprint: 3 attempts. Face: 3 attempts (a blurred/dark frame doesn't count; click **Verify face now** to retry).
- Person presses **D** on the keypad to cancel. Operator can click **Reset checkpoint**.

---

## 5. Managing people
Open **Enrolled People** → search by name, UID or ID number → **Open**.

| Button | Effect |
|---|---|
| Print pass / Download QR | re-print the pass |
| Edit details | change personal details (UID stays the same) |
| Re-capture face | new face photos (e.g. appearance changed) |
| Re-enroll fingerprint | store the finger again (same slot) |
| **Block** | person is denied at step 1 immediately ("UID blocked") |
| Unblock | allow again |
| **Re-issue QR** | new QR. Old printed/lost passes stop working |
| Delete | removes the person and face data. Logs are kept |

**Lost pass?** → Re-issue QR → print the new pass.

---

## 6. When something is wrong

| You see | Do this |
|---|---|
| 🔴 ESP32 Controller | check its power and Wi-Fi; LCD shows the reason. The board finds the laptop automatically; Serial shows `[NET] laptop found` or why not |
| 🔴 Fingerprint Sensor (not found) | check sensor wires, restart the ESP32 |
| 🔴 ESP32-CAM | check its 5V supply. The red LED on it blinks slowly = no Wi-Fi |
| LCD `Server offline` | is `python app.py` still running? Windows firewall allowed? |
| Camera not working on website | use `http://localhost:5000` on the laptop; allow camera permission; close other camera apps |
| Genuine person's face keeps failing | better front light; Re-capture face; increase `FACE_THRESHOLD` in `config.py` |
| QR not reacting | hold it flat 10-20 cm from the camera, steady, no glare; it only works at step 4 |
| "Checkpoint is busy" when enrolling a finger | a crossing is in progress. Finish it or click Reset checkpoint |

## 7. Demo without hardware
`config.py` → `SIMULATOR_ENABLED = True`. On **Border Checkpoint** open
**Test without hardware**: enter a UID, click *Correct finger*, let the webcam check the face,
click *Show correct QR* → ACCESS GRANTED. Try *Wrong finger* / *Show fake QR* to demonstrate denials.
On the enrollment page, *Simulate success* completes the fingerprint step.

## 8. Backup and reset
- **Backup:** copy the whole `instance/` folder (database, face samples, secret key).
- **Start fresh:** stop the server, delete `instance/border.db` and `instance/faces/`, then type
  `fpclear` in the ESP32 Serial Monitor to erase stored fingerprints.
  Keep `instance/secret.key`. Deleting it invalidates every printed QR pass.

## 9. Suggested 5-minute demo script (project presentation)
1. Home page: explain the 4 factors and the hardware status chips.
2. Enroll a classmate live: details → face → fingerprint on the sensor → show UID + QR pass.
3. Checkpoint: classmate types UID → finger → face → QR → **gate opens**.
4. Show denials: wrong UID (check digit), wrong finger, a QR made on a phone with the same UID
   (**rejected: signature**), another person's face.
5. Audit Logs: every attempt with failed stage and face score; Export CSV.
6. Hardware page: live device log while pressing keys / scanning.
