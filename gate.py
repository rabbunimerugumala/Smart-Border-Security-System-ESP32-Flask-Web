"""gate.py - Live checkpoint state machine (single gate, kept in memory).

VERIFY flow (existing person crossing the border):

  IDLE --UID on keypad--> WAITING_FINGER --R307S match--> WAITING_FACE
       --laptop webcam match--> WAITING_QR --ESP32-CAM scan--> GRANTED
  Any failure -> DENIED.  GRANTED/DENIED auto-reset to IDLE after RESULT_HOLD seconds.
  Each WAITING_* step times out after STEP_TIMEOUT seconds.

ENROLL flow (new person, fingerprint part):
  IDLE --website "Enroll fingerprint"--> ENROLL --ESP32 reports ok/fail--> IDLE

`seq` increases on every change; the ESP32 redraws its LCD / LEDs only when it changes.
"""

import threading
import time
from collections import deque
from datetime import datetime

import config

STEPS = ["IDLE", "WAITING_FINGER", "WAITING_FACE", "WAITING_QR", "GRANTED", "DENIED", "ENROLL"]


def _short(text, n=16):
    return (text or "")[:n]


class Gate:
    def __init__(self):
        self.lock = threading.RLock()
        self.seq = 0
        self.job = 0
        self.on_result = None        # callback(result, stage, detail, uid, name, face_score)
        self.last_enroll = None      # result of the most recent enrollment job
        self.devices = {
            "main": {"last_seen": 0, "ip": None, "rssi": None, "fp_ok": None},
            "cam": {"last_seen": 0, "ip": None, "rssi": None},
        }
        self.events = deque(maxlen=60)   # hardware debug log shown on /hardware
        self._idle("Ready")

    # ---------- internal helpers ----------
    def _set(self, step, message):
        self.step = step
        self.message = message
        self.changed_at = time.time()
        self.seq += 1

    def _idle(self, message=None):
        if message is None:
            message = ("Enter UID on keypad and press #" if config.HARDWARE_KEYPAD
                       else "Type UID on the laptop screen")
        self.uid = None
        self.name = None
        self.person = None           # public_dict of the person being checked
        self.finger_slot = None
        self.finger_tries = 0
        self.face_tries = 0
        self.face_score = None
        self.reason = None
        self.fail_stage = None
        self.enroll = None
        self._set("IDLE", message)

    def log_event(self, device, text):
        self.events.appendleft({"t": datetime.now().strftime("%H:%M:%S"),
                                "dev": device, "text": text})

    # ---------- verify flow ----------
    def start(self, person):
        self._idle()
        self.uid = person.uid
        self.name = person.full_name
        self.person = person.public_dict()
        self.finger_slot = person.finger_slot
        self._set("WAITING_FINGER", "Place your finger on the sensor")

    def deny(self, stage, reason, uid=None, name=None):
        uid = uid or self.uid
        name = name or self.name or "Unknown"
        self.reason = reason
        self.fail_stage = stage
        self._set("DENIED", f"Access denied - {reason}")
        if self.on_result:
            self.on_result("DENIED", stage, reason, uid, name, self.face_score)

    def grant(self):
        self._set("GRANTED", "Access granted - gate opening")
        if self.on_result:
            self.on_result("GRANTED", "Complete", "All 4 checks passed",
                           self.uid, self.name, self.face_score)

    def reset(self, message=None):
        self._idle(message)

    # ---------- enrollment ----------
    def start_enroll(self, person):
        self._idle()
        self.job += 1
        self.enroll = {"job": self.job, "uid": person.uid, "name": person.full_name,
                       "slot": person.finger_slot, "status": "WAITING_DEVICE",
                       "message": "Waiting for ESP32 to start..."}
        self.last_enroll = dict(self.enroll)
        self._set("ENROLL", f"Fingerprint enrollment for {person.full_name}")

    def enroll_update(self, status, message):
        if not self.enroll:
            return
        self.enroll["status"] = status
        self.enroll["message"] = message
        self.last_enroll = dict(self.enroll)
        self.changed_at = time.time()      # progress keeps the job alive
        if status in ("OK", "FAILED", "CANCELLED"):
            self.enroll = None
            self._idle()

    # ---------- timeouts ----------
    def tick(self):
        """Called on every read. Handles timeouts and auto-reset."""
        age = time.time() - self.changed_at
        if self.step in ("GRANTED", "DENIED") and age > config.RESULT_HOLD:
            self._idle()
        elif self.step.startswith("WAITING_") and age > config.STEP_TIMEOUT:
            stage = {"WAITING_FINGER": "Fingerprint", "WAITING_FACE": "Face",
                     "WAITING_QR": "QR"}[self.step]
            self.deny(stage, f"{stage} timeout"[:16])
        elif self.step == "ENROLL" and age > config.ENROLL_TIMEOUT:
            self.enroll_update("FAILED", "Timed out - is the ESP32 online?")

    # ---------- what the 16x2 LCD should show ----------
    def lcd(self):
        first = (self.name or "").split(" ")[0]
        return {
            "IDLE": ("Border CheckPost",
                     "Enter UID + #" if config.HARDWARE_KEYPAD else "UID on laptop"),
            "WAITING_FINGER": (_short("Hi " + first), "Place finger"),
            "WAITING_FACE": ("Finger OK", "Face: see laptop"),
            "WAITING_QR": ("Face OK", "Show QR to cam"),
            "GRANTED": ("ACCESS GRANTED", _short(self.name)),
            "DENIED": ("ACCESS DENIED", _short(self.reason)),
            "ENROLL": ("Enroll finger", f"Slot {self.enroll['slot'] if self.enroll else '-'}"),
        }[self.step]

    # ---------- snapshots ----------
    def device_view(self):
        """Compact JSON for the ESP32 main controller."""
        l1, l2 = self.lcd()
        return {"seq": self.seq, "step": self.step, "lcd1": l1, "lcd2": l2,
                "kp": 1 if config.HARDWARE_KEYPAD else 0,
                "job": self.enroll["job"] if self.enroll else 0,
                "slot": self.enroll["slot"] if self.enroll else 0}

    def web_view(self):
        now = time.time()
        m, c = self.devices["main"], self.devices["cam"]
        return {
            "seq": self.seq, "step": self.step, "message": self.message,
            "keypad": "hardware" if config.HARDWARE_KEYPAD else "laptop",
            "person": self.person, "reason": self.reason, "fail_stage": self.fail_stage,
            "finger_tries_left": config.MAX_FINGER_TRIES - self.finger_tries,
            "face_tries_left": config.MAX_FACE_TRIES - self.face_tries,
            "face_score": self.face_score,
            "seconds_left": max(0, int(config.STEP_TIMEOUT - (now - self.changed_at)))
            if self.step.startswith("WAITING_") else None,
            "enroll": self.enroll, "last_enroll": self.last_enroll,
            "devices": {
                "main": {"online": now - m["last_seen"] < config.MAIN_OFFLINE_AFTER,
                         "fp_ok": m["fp_ok"], "ip": m["ip"], "rssi": m["rssi"],
                         "seen": int(now - m["last_seen"]) if m["last_seen"] else None},
                "cam": {"online": now - c["last_seen"] < config.CAM_OFFLINE_AFTER,
                        "ip": c["ip"], "rssi": c["rssi"],
                        "seen": int(now - c["last_seen"]) if c["last_seen"] else None},
            },
        }
