"""utils/identity.py - UID generation and signed QR payloads.

UID  : 6 digits, typed on the 4x4 keypad. The last digit is a Luhn check digit, so a
       mistyped digit is rejected instantly (same idea as credit-card numbers).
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


def luhn_digit(body: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def uid_is_valid(uid: str) -> bool:
    return (isinstance(uid, str) and uid.isdigit() and len(uid) == config.UID_LENGTH
            and luhn_digit(uid[:-1]) == uid[-1])


def generate_uid(exists) -> str:
    """Random UID with check digit. `exists(uid)` -> bool tells us if it is taken."""
    n = config.UID_LENGTH - 1
    while True:
        body = str(_rng.randint(10 ** (n - 1), 10 ** n - 1))
        uid = body + luhn_digit(body)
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
