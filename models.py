"""models.py - SQLite tables (via Flask-SQLAlchemy).

Person     : one enrolled traveller (details + biometric status, never raw biometrics).
AccessLog  : permanent audit trail of every GRANTED / DENIED attempt.

The live checkpoint state is kept in memory (see gate.py), not in the database,
so the ESP32 can poll it many times a second without disk writes.
"""

from datetime import datetime

from flask_sqlalchemy import SQLAlchemy

import config

db = SQLAlchemy()


class Person(db.Model):
    __tablename__ = "persons"

    id = db.Column(db.Integer, primary_key=True)
    uid = db.Column(db.String(12), unique=True, nullable=False, index=True)

    # Personal details
    full_name = db.Column(db.String(100), nullable=False)
    gender = db.Column(db.String(10))
    dob = db.Column(db.String(10))                 # YYYY-MM-DD
    nationality = db.Column(db.String(50), default="Indian")
    category = db.Column(db.String(40))            # Resident / Trader / Officer / Visitor ...
    id_type = db.Column(db.String(30))             # Aadhaar / Passport / Voter ID ...
    id_number = db.Column(db.String(30))
    phone = db.Column(db.String(15))
    address = db.Column(db.String(200))

    # Biometric status
    finger_slot = db.Column(db.Integer, unique=True)   # template slot inside the R307S
    finger_enrolled = db.Column(db.Boolean, default=False)
    face_samples = db.Column(db.Integer, default=0)

    status = db.Column(db.String(10), default="PENDING")  # PENDING / ACTIVE / BLOCKED
    qr_version = db.Column(db.Integer, default=1)          # bump to invalidate old QR passes

    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    last_verified_at = db.Column(db.DateTime)

    @property
    def face_enrolled(self):
        return (self.face_samples or 0) >= config.FACE_MIN_SAMPLES

    @property
    def biometrics_complete(self):
        return self.face_enrolled and bool(self.finger_enrolled)

    @property
    def masked_id(self):
        """ID document number with all but the last 4 characters hidden."""
        n = self.id_number or ""
        return ("X" * max(0, len(n) - 4) + n[-4:]) if n else "-"

    def refresh_status(self):
        """PENDING becomes ACTIVE automatically once face + fingerprint are enrolled."""
        if self.status == "PENDING" and self.biometrics_complete:
            self.status = "ACTIVE"

    def public_dict(self):
        """Details shown at the checkpoint. No face photo, no QR, masked ID number."""
        return {
            "uid": self.uid,
            "full_name": self.full_name,
            "gender": self.gender or "-",
            "dob": self.dob or "-",
            "nationality": self.nationality or "-",
            "category": self.category or "-",
            "id_type": self.id_type or "-",
            "id_masked": self.masked_id,
            "status": self.status,
            "enrolled_on": self.created_at.strftime("%d %b %Y") if self.created_at else "-",
        }


class AccessLog(db.Model):
    __tablename__ = "access_logs"

    id = db.Column(db.Integer, primary_key=True)
    uid = db.Column(db.String(12))
    name = db.Column(db.String(100))
    result = db.Column(db.String(8))          # GRANTED / DENIED
    stage = db.Column(db.String(20))          # UID / Fingerprint / Face / QR / Timeout
    detail = db.Column(db.String(200))
    face_score = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.now, index=True)
