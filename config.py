"""config.py - All tunable settings in one place.

Edit values here instead of hunting through the code. Values that must match
the ESP32 firmware are marked  [FIRMWARE].
"""

import os
import secrets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")          # local data (git-ignored)
FACES_DIR = os.path.join(INSTANCE_DIR, "faces")            # face samples per UID
DB_PATH = os.path.join(INSTANCE_DIR, "border.db")          # SQLite database

# ---- Server ----
HOST = "0.0.0.0"          # listen on all interfaces so the ESP32 boards can reach it
PORT = 5000               # [FIRMWARE] SERVER_URL uses this port
# The ESP32 boards find this laptop by themselves (no IP in the firmware): they broadcast a
# question on this UDP port and the laptop answers, signed with DEVICE_KEY.
DISCOVERY_PORT = 5005     # [FIRMWARE] DISCOVERY_PORT must match

# ---- Hardware link ----
# [FIRMWARE] sent by both ESP32 boards as X-Device-Key. The repo is public, so set your own
# value (env var BSS_DEVICE_KEY or edit here) and put the same value in both .ino files.
DEVICE_KEY = os.environ.get("BSS_DEVICE_KEY", "BSS-DEVICE-2026")
MAIN_OFFLINE_AFTER = 6           # seconds without a poll -> ESP32 main shown offline
CAM_OFFLINE_AFTER = 30           # seconds without a heartbeat -> ESP32-CAM shown offline

# ---- Where the UID is typed (step 1) ----
# True  : (default) the person types the UID on the 4x4 keypad wired to the ESP32.
# False : UID typed on the laptop (Border Checkpoint page: UID box + number pad). ESP32 keypad off.
# Normally switched with the "UID entry" button on the Checkpoint / Hardware page; the choice is
# saved in instance/settings.json. This value is only the default for a fresh installation.
# The ESP32 follows the mode automatically (no re-upload needed).
HARDWARE_KEYPAD = True
SETTINGS_PATH = os.path.join(INSTANCE_DIR, "settings.json")

# ---- Test panel ----
# Shows "Test without hardware" buttons on the checkpoint page. Turn off for the final demo
# if you want only real hardware to drive the flow.
SIMULATOR_ENABLED = True

# ---- Identity ----
UID_LENGTH = 6            # digits typed on the keypad: only 0-6 are used, last one is a check digit
MAX_FINGER_SLOT = 127     # R307S / AS608 template slots used: 1..127

# ---- Verification rules ----
STEP_TIMEOUT = 60         # seconds allowed per step before the attempt is denied
RESULT_HOLD = 6           # seconds GRANTED / DENIED stays on screen before reset
ENROLL_TIMEOUT = 90       # seconds for a fingerprint enrollment job
MAX_FINGER_TRIES = 3      # wrong fingerprints allowed before DENIED
MAX_FACE_TRIES = 3        # failed face checks allowed before DENIED

# ---- Face recognition (MediaPipe + LBPH) ----
FACE_SAMPLES = 5          # frames captured at enrollment
FACE_MIN_SAMPLES = 3      # at least this many must contain one clear face
FACE_THRESHOLD = 70.0     # LBPH distance: lower = more similar. Raise if real users fail,
                          # lower if strangers pass. Score is shown on screen after each check.


def load_secret():
    """Per-installation secret used to sign QR codes. Created once, kept in instance/."""
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    path = os.path.join(INSTANCE_DIR, "secret.key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()
