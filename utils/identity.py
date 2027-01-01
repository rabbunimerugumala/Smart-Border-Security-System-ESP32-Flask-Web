"""utils/identity.py - UID generation and signed QR payloads.

UID  : 6 digits, typed on the 4x4 keypad, using ONLY the digits 0-6 (keys 7, 8, 9 are never
       needed). The last digit is a mod-7 check digit (weights 1..5), so any single mistyped
       digit and any swap of two digits is rejected instantly.
QR   : "BSS:<uid>:<signature>". The signature is an HMAC of the UID made with a secret
       that only the laptop knows, so knowing someone's UID is NOT enough to print a
       working QR. Uses only QR alphanumeric characters -> smallest QR (Version 1),
       which the ESP32-CAM decodes fastest.
"""

import hashlib
import hmac
import io
import random

import qrcode

import config

_rng = random.SystemRandom()


UID_DIGITS = "0123456"          # keypad keys used in a UID (7, 8, 9 never appear)
_BASE = len(UID_DIGITS)
_WEIGHTS = (1, 2, 3, 4, 5)       # distinct and non-zero mod 7 -> catches typos and swaps


def check_digit(body: str) -> str:
    total = sum(w * int(ch) for w, ch in zip(_WEIGHTS, body))
    return str((-total) % _BASE)


def uid_is_valid(uid: str) -> bool:
    return (isinstance(uid, str) and len(uid) == config.UID_LENGTH
            and all(ch in UID_DIGITS for ch in uid) and uid[0] != "0"
            and check_digit(uid[:-1]) == uid[-1])


def generate_uid(exists) -> str:
    """Random UID (digits 0-6 only) + check digit. `exists(uid)` -> bool tells us if it is taken."""
    n = config.UID_LENGTH - 1
    while True:
        body = _rng.choice(UID_DIGITS[1:]) + "".join(_rng.choice(UID_DIGITS) for _ in range(n - 1))
        uid = body + check_digit(body)
        if not exists(uid):
            return uid


def _signature(secret: str, uid: str, version: int) -> str:
    msg = f"{uid}:{version}".encode()
    return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()[:8].upper()


def qr_payload(secret: str, uid: str, version: int) -> str:
    return f"BSS:{uid}:{_signature(secret, uid, version)}"


def parse_qr(data: str):
    """Return (uid, signature) or (None, None) if the text is not one of our passes."""
    parts = (data or "").strip().upper().split(":")
    if len(parts) != 3 or parts[0] != "BSS":
        return None, None
    return parts[1], parts[2]


def qr_signature_ok(secret: str, uid: str, version: int, signature: str) -> bool:
    return hmac.compare_digest(_signature(secret, uid, version), signature or "")


def qr_png(payload: str) -> bytes:
    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_M,
                       box_size=10, border=4)
    qr.add_data(payload)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return buf.getvalue()
