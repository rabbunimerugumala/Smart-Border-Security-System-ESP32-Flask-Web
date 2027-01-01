# System Design: Smart Border Security System

This document explains **how the whole system works internally**: architecture, data flow,
verification logic, database, face recognition, security and design decisions.
(Diagrams use Mermaid. They render on GitHub and in VS Code's Markdown preview with a Mermaid extension.)

---

## 1. Problem statement
Manual border checks rely on looking at an ID card, which can be forged or borrowed. This project
verifies a person with **multi-factor authentication**, combining *something they know*,
*something they are* (twice) and *something they have*:

| Factor | Type | Device |
|---|---|---|
| UID typed on keypad | knowledge | 4x4 keypad + ESP32 |
| Fingerprint | biometric | R307S optical sensor + ESP32 |
| Face | biometric | laptop webcam + MediaPipe |
| Signed QR pass | possession | ESP32-CAM |

A person is allowed through **only if all four belong to the same enrolled identity**.

---

## 2. Architecture

```mermaid
flowchart LR
  subgraph HW1[ESP32 DevKit V1 - Main Controller]
    KP[4x4 Keypad] --> MCU
    FP[R307S Fingerprint] <-->|UART2 57600| MCU((ESP32))
    MCU --> LCD[16x2 I2C LCD]
    MCU --> LED[3 LEDs: green STEP / green GRANTED / red]
    MCU --> BZ[Buzzer]
    MCU --> SV[Servo Gate]
  end
  subgraph HW2[ESP32-CAM]
    CAM[OV2640 camera] --> QRD((QR decoder))
  end
  subgraph LAP[Laptop - Flask server]
    API[Device API] --> GATE[Gate state machine<br/>gate.py]
    WEB[Website + Web API] --> GATE
    GATE --> DB[(SQLite<br/>border.db)]
    WEB --> FACE[Face engine<br/>MediaPipe + LBPH]
    FACE --> FS[(instance/faces)]
    WC[Webcam] --> WEB
  end
  MCU <-->|Wi-Fi HTTP JSON| API
  QRD -->|Wi-Fi HTTP JSON| API
  OP[Operator browser] <--> WEB
```

**Design principle: thin clients, one brain.** All decisions (is the UID valid? does the finger
match this person? is the QR genuine?) happen in one place, the Flask server. The ESP32 boards only
read sensors and show what the server says. Benefits:
- one source of truth. The LCD, LEDs and website can never disagree.
- changing rules or messages needs no re-flashing.
- the secret key and database never leave the laptop.

### 2.1 Software layers

| File | Layer | Responsibility |
|---|---|---|
| `app.py` | Controller | HTTP routes: pages, web API, device API, test panel |
| `gate.py` | Domain logic | Live checkpoint state machine, timeouts, LCD text, device status, event log |
| `models.py` | Data | `Person`, `AccessLog` tables |
| `utils/face_engine.py` | Service | face detection, quality checks, alignment, matching |
| `utils/identity.py` | Service | UID generation (digits 0-6 + check digit), QR signing / verification, QR image |
| `config.py` | Config | every tunable value |
| `templates/`, `static/` | View | Jinja2 pages, CSS, small JS helpers |

### 2.2 Why the live state is in memory, not in the database
The ESP32 polls about 3 times per second. Writing the state to SQLite on every poll would waste disk
writes and slow responses. The live state (`Gate` object) is held in RAM behind a lock.
**Permanent things** (people, logs) go to SQLite. If the server restarts mid-check, the check simply
starts again from IDLE, which is the safe behaviour.

---

## 3. Enrollment flow (new person)

```mermaid
sequenceDiagram
  actor Op as Operator
  participant W as Website (/enroll)
  participant S as Flask server
  participant E as ESP32 + R307S
  Op->>W: Fill personal details
  W->>S: POST /api/enroll/details
  S->>S: validate, check duplicate ID document<br/>generate UID (0-6 + check digit), reserve free finger slot
  S-->>W: uid=558130, slot=3  (status PENDING)
  Op->>W: Capture face (webcam, 5 frames)
  W->>S: POST /api/enroll/558130/face
  S->>S: MediaPipe: 1 face? close? frontal? bright?<br/>align + save samples + passport photo
  S-->>W: 5 samples saved
  Op->>W: Start fingerprint enrollment
  W->>S: POST /api/enroll/558130/finger
  S->>S: gate.step = ENROLL, job=4, slot=3
  E->>S: GET /api/device/poll
  S-->>E: step ENROLL, job 4, slot 3
  E->>E: LCD "Place finger" → image 1 → duplicate search
  E->>S: progress (found_slot?)
  S-->>E: continue=true
  E->>E: "Remove finger" → "Place again" → image 2 → createModel → storeModel(3)
  E->>S: status ok
  S->>S: finger_enrolled=True → status ACTIVE
  W->>S: poll /api/gate → enroll OK
  W-->>Op: Show UID + signed QR → Print pass
```

**Person status lifecycle:**
```mermaid
stateDiagram-v2
  [*] --> PENDING: details saved
  PENDING --> ACTIVE: face AND fingerprint enrolled
  ACTIVE --> BLOCKED: operator blocks
  BLOCKED --> ACTIVE: operator unblocks
  PENDING --> [*]: deleted
  ACTIVE --> [*]: deleted
  BLOCKED --> [*]: deleted
```

---

## 4. Verification flow (crossing the border)

```mermaid
sequenceDiagram
  actor P as Person
  participant E as ESP32 (keypad, R307S, LCD)
  participant S as Flask server
  participant W as Checkpoint page (laptop webcam)
  participant C as ESP32-CAM
  P->>E: types 558130 #
  E->>S: POST /api/device/uid
  S->>S: check digit ok? exists? ACTIVE? biometrics complete?
  S-->>E: WAITING_FINGER (LCD "Hi Rajesh / Place finger")
  S-->>W: person details shown (no photo, no QR)
  P->>E: finger on sensor
  E->>E: fingerFastSearch → slot 3
  E->>S: POST /api/device/finger {finger_id:3}
  S->>S: 3 == person's slot? (3 tries)
  S-->>E: WAITING_FACE (LCD "Face: see laptop")
  W->>W: auto countdown 3-2-1, capture 3 frames
  W->>S: POST /api/gate/face
  S->>S: MediaPipe + LBPH 1:1 and 1:N (3 tries)
  S-->>W: WAITING_QR
  P->>C: shows QR pass
  C->>S: POST /api/device/qr {data}
  S->>S: format ok? same UID? HMAC signature ok?
  S->>S: GRANTED + AccessLog
  E->>S: poll → GRANTED
  E->>E: all LEDs + green, 2 beeps, servo open 5 s
```

### 4.1 Gate state machine (`gate.py`)
```mermaid
stateDiagram-v2
  [*] --> IDLE
  IDLE --> WAITING_FINGER: valid UID
  IDLE --> DENIED: invalid / unknown / blocked / incomplete
  WAITING_FINGER --> WAITING_FACE: slot matches
  WAITING_FINGER --> DENIED: 3 wrong fingers or 60 s
  WAITING_FACE --> WAITING_QR: face matches
  WAITING_FACE --> DENIED: 3 mismatches or 60 s
  WAITING_QR --> GRANTED: genuine QR of same UID
  WAITING_QR --> DENIED: fake / other / revoked QR or 60 s
  GRANTED --> IDLE: after 6 s
  DENIED --> IDLE: after 6 s
  IDLE --> ENROLL: website starts fingerprint enrollment
  ENROLL --> IDLE: ok / failed / cancelled / 90 s
  WAITING_FINGER --> IDLE: keypad D / reset
  WAITING_FACE --> IDLE: keypad D / reset
  WAITING_QR --> IDLE: keypad D / reset
```
- **Timeouts are evaluated lazily.** `gate.tick()` runs on every request (the ESP32 polls constantly),
  so no background thread is needed.
- **`seq` counter**: increments on every change. Clients redraw only when it changes.
- **Thread safety**: Flask runs threaded; every state change happens inside `gate.lock`.
  The slow face matching runs *outside* the lock, then the state is re-checked (`seq` unchanged?)
  before applying the result. This prevents race conditions if someone presses Reset meanwhile.

### 4.2 Retry policy

| Step | Free retries | Counted failures before DENIED |
|---|---|---|
| Fingerprint | unclear image (not sent) | 3 wrong fingers |
| Face | no face / dark / not frontal (not counted) | 3 mismatches |
| QR | ignored while not at step 4 | 1 (a wrong QR at step 4 is denied immediately) |

---

## 5. Database (SQLite, `instance/border.db`)

```mermaid
erDiagram
  PERSONS ||--o{ ACCESS_LOGS : "uid (soft link)"
  PERSONS {
    int id PK
    string uid UK "6 digits 0-6, check digit"
    string full_name
    string gender
    string dob
    string nationality
    string category
    string id_type
    string id_number
    string phone
    string address
    int finger_slot UK "R307S slot"
    bool finger_enrolled
    int face_samples
    string status "PENDING/ACTIVE/BLOCKED"
    int qr_version
    datetime created_at
    datetime updated_at
    datetime last_verified_at
  }
  ACCESS_LOGS {
    int id PK
    string uid
    string name
    string result "GRANTED/DENIED"
    string stage "UID/Fingerprint/Face/QR/Complete"
    string detail
    float face_score
    datetime created_at
  }
```
- Logs store the UID and name as text (not a foreign key), so **deleting a person keeps their history**.
- **No raw biometric data is in the database.** Fingerprint templates live only inside the R307S
  sensor (the DB stores only the slot number). Face samples are grey 160×160 crops in `instance/faces/<uid>/`.
- The ID document number is shown **masked** (`XXXXXXXX9012`) at the checkpoint.

---

## 6. Identity design

### 6.1 UID with check digit
`UID = 5 random digits + 1 check digit`, using **only the digits 0-6** (e.g. `50564` + `6`).
- keys 7, 8, 9 are never needed, so the keypad only uses rows 1, 2 and 4
- check digit = `(-(1*d1 + 2*d2 + 3*d3 + 4*d4 + 5*d5)) mod 7`
- random (cryptographic RNG), so UIDs cannot be guessed from personal data
- the check digit catches every single-digit typo and every swap of two neighbouring digits,
  so `Invalid UID` appears before any database lookup
- 14,406 possible UIDs (first digit 1-6), enough for a check post

### 6.2 Signed QR
```
payload   = "BSS:" + uid + ":" + sig
sig       = HMAC_SHA256(secret_key, uid + ":" + qr_version)[0:8].upper()
secret    = 64 hex chars, generated once in instance/secret.key
```
| Attack | Result |
|---|---|
| Print a QR containing only the UID | rejected: wrong format |
| Make `BSS:<uid>:<random>` | rejected: signature check fails (1 in 4 billion chance) |
| Show a stolen pass of someone else | rejected: UID differs from the one typed + finger/face fail |
| Use an old pass after re-issue | rejected: `qr_version` changed, so the signature changed |

`hmac.compare_digest` is used (constant-time comparison).

---

## 7. Face recognition pipeline (`utils/face_engine.py`)

```mermaid
flowchart LR
  A[JPEG frame from webcam] --> B[MediaPipe Face Mesh<br/>468 landmarks]
  B --> C{Quality checks}
  C -->|0 or 2+ faces| X[reject: retry]
  C -->|face < 18% width| X
  C -->|nose off-centre > 35%| X
  C -->|mean brightness < 45| X
  C -->|ok| D[Align: eyes horizontal,<br/>fixed eye distance & position]
  D --> E[160x160 grey + CLAHE]
  E --> F[LBPH distance]
```
1. **Detection & landmarks**: MediaPipe Face Mesh (Google, free, offline, CPU). Gives 468 points.
2. **Quality gate**: exactly one face, close enough, looking straight (nose tip vs eye midpoint),
   enough light. A bad frame gives a helpful message ("Move closer", "Too dark") and is not counted as a failure.
3. **Alignment**: eye centres from landmarks 33/133 and 362/263. The image is rotated so the eyes
   are level, scaled so the eye distance = 42% of the crop, and placed at 38% height. Every face crop
   becomes geometrically comparable, which is the biggest accuracy gain for LBPH.
4. **Normalisation**: greyscale + CLAHE (local contrast) to reduce lighting differences.
5. **LBPH (Local Binary Patterns Histograms)**: each pixel is compared with its 8 neighbours to make a
   binary code. Histograms of these codes over an 8×8 grid form the face descriptor. The distance is a
   chi-square histogram difference: **lower = more similar**.
6. **Decision** (3 live frames, median distance):
   - **1:1**: distance to the claimed person's 5 samples must be `< FACE_THRESHOLD` (default 70)
   - **1:N**: a model trained on *all* enrolled people must not rank someone else closer in the
     majority of frames. This blocks look-alikes as the database grows.
7. The score is shown on screen and saved in the audit log, so the threshold can be tuned from real data.

**Why MediaPipe + LBPH:** fully free and offline, runs in real time on a normal laptop CPU,
no GPU, no internet, small install. **Limitation:** no liveness detection, so a good printed
photo may pass the face step. It still has to pass fingerprint + UID + signed QR. Future work:
blink detection from Face Mesh landmarks, or a deep embedding model.

---

## 8. Communication design

| Choice | Reason |
|---|---|
| HTTP + JSON over Wi-Fi | built into the ESP32 core, easy to debug with a browser/curl |
| ESP32 **polls** (pull) instead of server push | no open ports on the ESP32, survives Wi-Fi drops, simple |
| 300 ms poll | LCD feels instant; ~3 small requests/s is nothing for Flask |
| Server writes the LCD text | messages can change without re-flashing |
| `X-Device-Key` header | blocks other devices on the network from faking keypad/QR input |
| 409 for "not now" | ESP32-CAM can scan continuously without causing denials |
| Heartbeat (CAM) every 10 s | website shows whether the camera is alive |

---

## 9. Website design
- **Light government theme**: navy header, saffron/white/green strip, white cards, clear status colours
  (green granted, red denied, amber pending).
- **Mobile friendly**: responsive grid. On phones the menu collapses and tables become stacked cards,
  so no page scrolls sideways (verified at 390 px width).
- **No frameworks, works offline**: plain HTML/CSS/JS, no CDN.
- **Live updates**: the checkpoint page polls `/api/gate` every 0.8 s.
- **Privacy at checkpoint**: the operator sees details but **not** the enrolled photo or QR, so the
  face check cannot be "helped" by looking at the stored photo.
- Webcam works only on `http://localhost` (browser security rule), which is why the operator
  uses the website on the laptop itself.

---

## 10. Reliability features

| Risk | Handling |
|---|---|
| Wi-Fi drops | both boards auto-reconnect; LCD "WiFi lost"; red LED blinks |
| Laptop server stopped | LCD "Server offline"; HTTP timeouts 1.5/3 s, never freezes |
| Person walks away mid-check | 60 s step timeout → DENIED and logged → IDLE |
| Sensor missing | board still boots, reports `fp=0`, website shows "Fingerprint Sensor (not found)" |
| Duplicate fingerprint at enrollment | sensor search + database check → rejected |
| Duplicate ID document | rejected at details step |
| Same QR seen many times | CAM 4 s de-duplication + server step check |
| Double beep/gate trigger | `seq` change detection |
| Operator presses Reset during face matching | result discarded (seq re-check) |
