"""app.py - Smart Border Security System (Flask server running on the laptop).

Pages
  /             Home: today's numbers, hardware status, quick actions
  /enroll       New person: details -> face (webcam) -> fingerprint (R307S) -> UID + QR pass
  /checkpoint   Live border check: UID (keypad) -> fingerprint -> face (webcam) -> QR (ESP32-CAM)
  /people       Enrolled people, search, status
  /person/<uid> Digital pass (printable) + manage biometrics
  /logs         Audit trail (+ CSV export)
  /hardware     ESP32 status, live device event log, wiring summary (for debugging)

Device API (ESP32 boards, header X-Device-Key)
  GET  /api/device/poll        main controller polls state (~3x per second)
  POST /api/device/uid         {"uid": "123455"}           keypad entry
  POST /api/device/finger      {"finger_id": 5, "confidence": 120}   (-1 = no match)
  POST /api/device/cancel      keypad D = cancel current check
  POST /api/device/enroll      {"job":1,"status":"progress|ok|fail","message":"..","found_slot":0}
  POST /api/device/qr          {"data": "BSS:123455:AB12CD34"} from ESP32-CAM
  GET  /api/device/heartbeat   ESP32-CAM alive signal
"""

import csv
import hmac
import io
import json
import os
import re
import socket
import threading
import time
from datetime import date, datetime
from functools import wraps

from flask import (Flask, Response, abort, jsonify, render_template, request,
                   send_file)

import config
from gate import Gate
from models import AccessLog, Person, db
from utils import face_engine
from utils.identity import (generate_uid, parse_qr, qr_payload, qr_png,
                            qr_signature_ok, uid_is_valid)

os.makedirs(config.FACES_DIR, exist_ok=True)

app = Flask(__name__)
app.config.update(
    SQLALCHEMY_DATABASE_URI="sqlite:///" + config.DB_PATH.replace("\\", "/"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=16 * 1024 * 1024,
)
SECRET = config.load_secret()


def load_settings():
    """Apply settings saved from the website (instance/settings.json) over config.py defaults."""
    try:
        with open(config.SETTINGS_PATH) as f:
            saved = json.load(f)
        config.HARDWARE_KEYPAD = bool(saved.get("hardware_keypad", config.HARDWARE_KEYPAD))
    except (OSError, ValueError):
        pass


def save_settings():
    with open(config.SETTINGS_PATH, "w") as f:
        json.dump({"hardware_keypad": config.HARDWARE_KEYPAD}, f)


load_settings()
db.init_app(app)
gate = Gate()


def _write_log(result, stage, detail, uid, name, face_score):
    db.session.add(AccessLog(uid=uid, name=name, result=result, stage=stage,
                             detail=detail, face_score=face_score))
    if result == "GRANTED":
        p = Person.query.filter_by(uid=uid).first()
        if p:
            p.last_verified_at = datetime.now()
    db.session.commit()


gate.on_result = _write_log


@app.before_request
def csrf_guard():
    """Browser state changes must be same-origin JSON requests (blocks CSRF from other sites).
    Device routes are protected separately by X-Device-Key."""
    if request.method != "POST" or request.path.startswith("/api/device/"):
        return None
    if not request.is_json:
        return fail("JSON request required", 415)
    origin = request.headers.get("Origin") or request.headers.get("Referer")
    if origin and origin.split("://", 1)[-1].split("/", 1)[0] != request.host:
        return fail("Cross-site request blocked", 403)
    return None


@app.context_processor
def inject_globals():
    return {"sim_enabled": config.SIMULATOR_ENABLED, "uid_len": config.UID_LENGTH,
            "config_samples": config.FACE_SAMPLES, "now": datetime.now(),
            "hw_keypad": config.HARDWARE_KEYPAD}


def ok(msg="OK", **extra):
    return jsonify({"ok": True, "msg": msg, **extra})


def fail(msg, code=400, **extra):
    return jsonify({"ok": False, "msg": msg, **extra}), code


def person_or_404(uid):
    p = Person.query.filter_by(uid=uid).first()
    if not p:
        abort(404)
    return p


def face_uids():
    return [p.uid for p in Person.query.filter(Person.face_samples >= config.FACE_MIN_SAMPLES)]


def next_free_slot():
    used = {s for (s,) in db.session.query(Person.finger_slot) if s}
    for slot in range(1, config.MAX_FINGER_SLOT + 1):
        if slot not in used:
            return slot
    return None


# =====================================================================
#  Core actions (shared by real hardware and the test panel)
# =====================================================================

def do_uid(uid, source):
    uid = re.sub(r"\D", "", str(uid or ""))
    with gate.lock:
        gate.tick()
        if gate.step in ("GRANTED", "DENIED"):     # next person types during result screen
            gate.reset()
        if gate.step != "IDLE":
            return False, "Busy, wait", 409
        gate.log_event(source, f"UID entered: {uid or '(empty)'}")
        if not uid_is_valid(uid):
            gate.deny("UID", "Invalid UID", uid=uid)
            return False, "Invalid UID", 200
        p = Person.query.filter_by(uid=uid).first()
        if not p:
            gate.deny("UID", "Not registered", uid=uid)
            return False, "Not registered", 200
        if p.status == "BLOCKED":
            gate.deny("UID", "UID blocked", uid=uid, name=p.full_name)
            return False, "UID blocked", 200
        if not p.biometrics_complete:
            gate.deny("UID", "Enrol incomplete", uid=uid, name=p.full_name)
            return False, "Enrol incomplete", 200
        gate.start(p)
        return True, "Place finger", 200


def do_finger(finger_id, confidence, source):
    with gate.lock:
        gate.tick()
        if gate.step != "WAITING_FINGER":
            return False, "Not expected", 409
        gate.log_event(source, f"Finger result: slot {finger_id} (conf {confidence}), "
                               f"expected slot {gate.finger_slot}")
        if finger_id == gate.finger_slot:
            gate._set("WAITING_FACE", "Look at the laptop camera")
            return True, "Finger OK", 200
        gate.finger_tries += 1
        left = config.MAX_FINGER_TRIES - gate.finger_tries
        if left <= 0:
            gate.deny("Fingerprint", "Finger mismatch")
            return False, "Finger mismatch", 200
        gate.message = f"Fingerprint not matched - {left} tries left"
        gate.seq += 1
        return False, f"Retry ({left} left)", 200


def do_qr(data, source):
    with gate.lock:
        gate.tick()
        if gate.step != "WAITING_QR":
            gate.log_event(source, f"QR ignored (step {gate.step}): {data[:30]}")
            return False, "Not expected now", 409
        gate.log_event(source, f"QR scanned: {data[:30]}")
        uid, sig = parse_qr(data)
        if not uid:
            gate.deny("QR", "Invalid QR")
            return False, "Invalid QR", 200
        if uid != gate.uid:
            gate.deny("QR", "QR not matching")
            return False, "QR not matching", 200
        p = Person.query.filter_by(uid=uid).first()
        if not p or not qr_signature_ok(SECRET, uid, p.qr_version, sig):
            gate.deny("QR", "QR not valid")
            return False, "QR not valid", 200
        gate.grant()
        return True, "Access granted", 200


def do_enroll_report(job, status, message, found_slot, source):
    with gate.lock:
        e = gate.enroll
        if not e or job != e["job"]:
            return {"continue": False, "msg": "Job cancelled"}
        gate.log_event(source, f"Enroll job {job}: {status} - {message}")
        if found_slot and found_slot != e["slot"]:
            other = Person.query.filter_by(finger_slot=found_slot).first()
            if other and other.uid != e["uid"]:
                gate.enroll_update("FAILED", f"This finger is already enrolled for "
                                             f"{other.full_name} (UID {other.uid})")
                return {"continue": False, "msg": "Already enrolled"}
        if status == "ok":
            p = Person.query.filter_by(uid=e["uid"]).first()
            if p:
                p.finger_enrolled = True
                p.refresh_status()
                db.session.commit()
            gate.enroll_update("OK", f"Fingerprint stored in sensor slot {e['slot']}")
            return {"continue": False, "msg": "Saved"}
        if status == "fail":
            gate.enroll_update("FAILED", message or "Enrollment failed")
            return {"continue": False, "msg": "Failed"}
        gate.enroll_update("IN_PROGRESS", message or "In progress")
        return {"continue": True, "msg": "OK"}


# =====================================================================
#  Device API (ESP32 main controller + ESP32-CAM)
# =====================================================================

def device_api(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not hmac.compare_digest(request.headers.get("X-Device-Key", ""), config.DEVICE_KEY):
            gate.log_event("?", f"Rejected {request.path}: wrong X-Device-Key "
                                f"from {request.remote_addr}")
            return fail("Bad device key", 403)
        return f(*a, **kw)
    return wrapper


def _seen(dev):
    d = gate.devices[dev]
    first = not d["last_seen"] or time.time() - d["last_seen"] > 10
    d["last_seen"] = time.time()
    d["ip"] = request.remote_addr
    rssi = request.args.get("rssi")
    d["rssi"] = int(rssi) if rssi and rssi.lstrip("-").isdigit() else d["rssi"]
    if first:
        gate.log_event(dev, f"Connected from {request.remote_addr}")


@app.get("/api/device/poll")
@device_api
def device_poll():
    with gate.lock:
        _seen("main")
        fp = request.args.get("fp")
        if fp in ("0", "1"):
            gate.devices["main"]["fp_ok"] = fp == "1"
        gate.tick()
        return jsonify(gate.device_view())


@app.post("/api/device/uid")
@device_api
def device_uid():
    _seen("main")
    if not config.HARDWARE_KEYPAD:
        gate.log_event("main", "Keypad UID ignored: HARDWARE_KEYPAD = False (type UID on laptop)")
        return jsonify({"ok": False, "msg": "Use laptop"}), 409
    good, msg, code = do_uid((request.get_json(silent=True) or {}).get("uid"), "main")
    return jsonify({"ok": good, "msg": msg}), code


@app.post("/api/device/finger")
@device_api
def device_finger():
    _seen("main")
    data = request.get_json(silent=True) or {}
    try:
        fid = int(data.get("finger_id", -1))
    except (TypeError, ValueError):
        fid = -1
    good, msg, code = do_finger(fid, data.get("confidence", 0), "main")
    return jsonify({"ok": good, "msg": msg}), code


@app.post("/api/device/cancel")
@device_api
def device_cancel():
    _seen("main")
    with gate.lock:
        if gate.step.startswith("WAITING_"):
            gate.log_event("main", "Check cancelled from keypad (D)")
            gate.reset("Cancelled at keypad")
    return ok("Cancelled")


@app.post("/api/device/enroll")
@device_api
def device_enroll():
    _seen("main")
    d = request.get_json(silent=True) or {}
    res = do_enroll_report(int(d.get("job", 0)), str(d.get("status", "")),
                           str(d.get("message", ""))[:120], int(d.get("found_slot", 0) or 0),
                           "main")
    return jsonify(res)


@app.post("/api/device/qr")
@device_api
def device_qr():
    _seen("cam")
    data = str((request.get_json(silent=True) or {}).get("data", ""))[:120]
    good, msg, code = do_qr(data, "cam")
    return jsonify({"ok": good, "msg": msg}), code


@app.get("/api/device/heartbeat")
@device_api
def device_heartbeat():
    _seen(request.args.get("dev", "cam") if request.args.get("dev") in ("cam", "main") else "cam")
    return ok("alive")


# =====================================================================
#  Web API (browser)
# =====================================================================

@app.get("/api/gate")
def api_gate():
    with gate.lock:
        gate.tick()
        return jsonify(gate.web_view())


@app.post("/api/settings/keypad")
def api_settings_keypad():
    """Mode button: where the UID is typed. {"hardware": false} = laptop, true = ESP32 keypad."""
    hardware = bool((request.get_json(silent=True) or {}).get("hardware"))
    with gate.lock:
        config.HARDWARE_KEYPAD = hardware
        save_settings()
        if gate.step == "IDLE":
            gate.reset()            # new idle message + seq bump -> ESP32 redraws its LCD
        else:
            gate.seq += 1
        gate.log_event("laptop", "UID entry mode -> " + ("ESP32 keypad" if hardware else "laptop"))
    return ok("UID entry: " + ("ESP32 keypad" if hardware else "laptop"), hardware=hardware)


@app.post("/api/gate/uid")
def api_gate_uid():
    """UID typed on the laptop (Border Checkpoint page). Always allowed: the only way in Laptop
    mode, and a backup next to the ESP32 keypad in keypad mode."""
    good, msg, code = do_uid((request.get_json(silent=True) or {}).get("uid"), "laptop")
    return jsonify({"ok": good, "msg": msg}), code


@app.post("/api/gate/reset")
def api_gate_reset():
    with gate.lock:
        if gate.enroll:
            gate.enroll_update("CANCELLED", "Cancelled by operator")
        gate.reset()
    return ok("Checkpoint reset")


@app.post("/api/gate/face")
def api_gate_face():
    images = (request.get_json(silent=True) or {}).get("images") or []
    with gate.lock:
        gate.tick()
        if gate.step != "WAITING_FACE":
            return fail("Not waiting for face", 409)
        uid, seq = gate.uid, gate.seq
    result = face_engine.verify(uid, images[:5], face_uids())   # slow part, outside lock
    with gate.lock:
        if gate.seq != seq or gate.step != "WAITING_FACE":
            return fail("Checkpoint state changed", 409)
        gate.face_score = result["score"]
        gate.log_event("laptop", f"Face check: {result['message']} (score {result['score']})")
        if result["ok"]:
            gate._set("WAITING_QR", "Show your QR pass to the ESP32-CAM")
            return ok(result["message"], score=result["score"])
        if result["score"] is None:            # bad frame (no face, dark...) - free retry
            gate.message = result["message"]
            gate.seq += 1
            return fail(result["message"], 200, retry=True)
        gate.face_tries += 1
        left = config.MAX_FACE_TRIES - gate.face_tries
        if left <= 0:
            gate.deny("Face", "Face mismatch")
            return fail("Face mismatch - access denied", 200, score=result["score"])
        gate.message = f"{result['message']} - {left} tries left"
        gate.seq += 1
        return fail(gate.message, 200, retry=True, score=result["score"])


# ---------------- enrollment ----------------

FIELDS = ["full_name", "gender", "dob", "nationality", "category", "id_type",
          "id_number", "phone", "address"]


@app.post("/api/enroll/details")
def api_enroll_details():
    d = {k: str((request.get_json(silent=True) or {}).get(k, "")).strip() for k in FIELDS + ["uid"]}
    if len(d["full_name"]) < 3:
        return fail("Enter the full name")
    if d["phone"] and not re.fullmatch(r"\d{10}", d["phone"]):
        return fail("Phone must be 10 digits")
    if d["dob"]:
        try:
            if datetime.strptime(d["dob"], "%Y-%m-%d").date() >= date.today():
                return fail("Date of birth must be in the past")
        except ValueError:
            return fail("Invalid date of birth")
    if not d["id_number"]:
        return fail("Enter the ID document number")
    d["id_number"] = d["id_number"].upper().replace(" ", "")

    if d["uid"]:                                    # editing an existing person
        p = person_or_404(d["uid"])
    else:
        slot = next_free_slot()
        if slot is None:
            return fail("All fingerprint slots are used")
        dup = Person.query.filter_by(id_type=d["id_type"], id_number=d["id_number"]).first()
        if dup:
            return fail(f"This {d['id_type']} is already enrolled (UID {dup.uid})")
        p = Person(uid=generate_uid(lambda u: Person.query.filter_by(uid=u).first() is not None),
                   finger_slot=slot, status="PENDING")
        db.session.add(p)
    for k in FIELDS:
        setattr(p, k, d[k])
    db.session.commit()
    return ok("Details saved", uid=p.uid, slot=p.finger_slot)


@app.post("/api/enroll/<uid>/face")
def api_enroll_face(uid):
    p = person_or_404(uid)
    images = (request.get_json(silent=True) or {}).get("images") or []
    count, problems = face_engine.save_enrollment(uid, images[:10])
    if count == 0:
        return fail("Face not captured clearly. " + (problems[0] if problems else ""),
                    problems=problems)
    p.face_samples = count
    p.refresh_status()
    db.session.commit()
    return ok(f"{count} face samples saved", count=count, problems=problems,
              photo=f"/photo/{uid}.jpg?t={int(time.time())}", status=p.status)


@app.post("/api/enroll/<uid>/finger")
def api_enroll_finger(uid):
    p = person_or_404(uid)
    with gate.lock:
        gate.tick()
        if gate.step != "IDLE":
            return fail("Checkpoint is busy. Finish or reset the current check first.", 409)
        if not p.finger_slot:
            p.finger_slot = next_free_slot()
            db.session.commit()
        gate.start_enroll(p)
        gate.log_event("laptop", f"Enrollment job {gate.job} started: UID {uid} -> slot {p.finger_slot}")
    return ok("Follow the instructions on the LCD", job=gate.job, slot=p.finger_slot)


@app.post("/api/enroll/cancel")
def api_enroll_cancel():
    with gate.lock:
        if gate.enroll:
            gate.enroll_update("CANCELLED", "Cancelled by operator")
    return ok("Cancelled")


# ---------------- person management ----------------

@app.post("/api/person/<uid>/status")
def api_person_status(uid):
    p = person_or_404(uid)
    status = (request.get_json(silent=True) or {}).get("status")
    if status == "BLOCKED":
        p.status = "BLOCKED"
    elif status == "ACTIVE":
        if not p.biometrics_complete:
            return fail("Enroll face and fingerprint first")
        p.status = "ACTIVE"
    else:
        return fail("Unknown status")
    db.session.commit()
    return ok(f"Status set to {p.status}")


@app.post("/api/person/<uid>/reissue_qr")
def api_person_reissue(uid):
    p = person_or_404(uid)
    p.qr_version = (p.qr_version or 1) + 1
    db.session.commit()
    return ok("New QR issued. Old printed passes no longer work.")


@app.post("/api/person/<uid>/delete")
def api_person_delete(uid):
    p = person_or_404(uid)
    face_engine.delete_person(uid)
    db.session.delete(p)
    db.session.commit()
    return ok("Record deleted")


# ---------------- test panel (no hardware needed) ----------------

@app.post("/api/sim/<action>")
def api_sim(action):
    if not config.SIMULATOR_ENABLED:
        return fail("Test panel disabled in config.py", 403)
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return fail("Test panel only works on the laptop itself (localhost)", 403)
    d = request.get_json(silent=True) or {}
    if action == "uid":
        good, msg, code = do_uid(d.get("uid"), "test")
    elif action == "finger":
        good, msg, code = do_finger(gate.finger_slot if d.get("match") else -1, 0, "test")
    elif action == "qr":
        p = Person.query.filter_by(uid=gate.uid).first() if gate.uid else None
        data = qr_payload(SECRET, p.uid, p.qr_version) if (p and d.get("valid")) else "BSS:000000:FAKE0000"
        good, msg, code = do_qr(data, "test")
    elif action == "enroll":
        job = gate.enroll["job"] if gate.enroll else 0
        res = do_enroll_report(job, "ok" if d.get("ok") else "fail",
                               "Simulated" if d.get("ok") else "Simulated failure", 0, "test")
        return jsonify({"ok": True, "msg": res["msg"]})
    else:
        return fail("Unknown action", 404)
    return jsonify({"ok": good, "msg": msg}), code


# =====================================================================
#  Pages
# =====================================================================

def _today_counts():
    start = datetime.combine(date.today(), datetime.min.time())
    q = AccessLog.query.filter(AccessLog.created_at >= start)
    return (q.filter(AccessLog.result == "GRANTED").count(),
            q.filter(AccessLog.result == "DENIED").count())


@app.get("/")
def home():
    granted, denied = _today_counts()
    stats = {
        "total": Person.query.count(),
        "active": Person.query.filter_by(status="ACTIVE").count(),
        "pending": Person.query.filter_by(status="PENDING").count(),
        "granted": granted, "denied": denied,
    }
    logs = AccessLog.query.order_by(AccessLog.id.desc()).limit(6).all()
    return render_template("home.html", stats=stats, logs=logs)


@app.get("/enroll")
def enroll_page():
    uid = request.args.get("uid")
    person = Person.query.filter_by(uid=uid).first() if uid else None
    return render_template("enroll.html", person=person,
                           start_step=request.args.get("step", "details"))


@app.get("/checkpoint")
def checkpoint_page():
    logs = AccessLog.query.order_by(AccessLog.id.desc()).limit(5).all()
    return render_template("checkpoint.html", logs=logs)


@app.get("/people")
def people_page():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    query = Person.query
    if q:
        like = f"%{q}%"
        query = query.filter(Person.full_name.ilike(like) | Person.uid.ilike(like)
                             | Person.id_number.ilike(like))
    if status in ("ACTIVE", "PENDING", "BLOCKED"):
        query = query.filter_by(status=status)
    return render_template("people.html", people=query.order_by(Person.id.desc()).all(),
                           q=q, status=status)


@app.get("/person/<uid>")
def person_page(uid):
    p = person_or_404(uid)
    logs = AccessLog.query.filter_by(uid=uid).order_by(AccessLog.id.desc()).limit(10).all()
    return render_template("person.html", p=p, logs=logs)


@app.get("/logs")
def logs_page():
    result = request.args.get("result", "")
    q = request.args.get("q", "").strip()
    query = AccessLog.query
    if result in ("GRANTED", "DENIED"):
        query = query.filter_by(result=result)
    if q:
        query = query.filter(AccessLog.uid.ilike(f"%{q}%") | AccessLog.name.ilike(f"%{q}%"))
    return render_template("logs.html", logs=query.order_by(AccessLog.id.desc()).limit(300).all(),
                           result=result, q=q)


def _csv_safe(value):
    """Stop spreadsheet formula injection (cells starting with = + - @ are prefixed with ')."""
    text = str(value if value is not None else "")
    return "'" + text if text[:1] in ("=", "+", "-", "@", chr(9), chr(13)) else text


@app.get("/logs.csv")
def logs_csv():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Time", "UID", "Name", "Result", "Stage", "Detail", "Face score"])
    for l in AccessLog.query.order_by(AccessLog.id.desc()):
        w.writerow([_csv_safe(v) for v in (
            l.created_at.strftime("%Y-%m-%d %H:%M:%S"), l.uid, l.name, l.result,
            l.stage, l.detail, l.face_score if l.face_score is not None else "")])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=access_logs.csv"})


@app.get("/hardware")
def hardware_page():
    local = request.remote_addr in ("127.0.0.1", "::1")    # show the key only on the laptop itself
    return render_template("hardware.html", server_ip=get_local_ip(), port=config.PORT,
                           device_key=config.DEVICE_KEY if local else "(shown only on the laptop)")


@app.get("/api/hardware/events")
def api_hw_events():
    return jsonify(list(gate.events))


# ---------------- images ----------------

@app.get("/photo/<uid>.jpg")
def photo(uid):
    path = face_engine.photo_path(uid)
    if not re.fullmatch(r"\d+", uid) or not os.path.exists(path):
        abort(404)
    return send_file(path, mimetype="image/jpeg", max_age=0)


@app.get("/qr/<uid>.png")
def qr_image(uid):
    p = person_or_404(uid)
    png = qr_png(qr_payload(SECRET, p.uid, p.qr_version))
    dl = request.args.get("download")
    return Response(png, mimetype="image/png", headers=(
        {"Content-Disposition": f"attachment; filename=QR_{uid}.png"} if dl else {}))


@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"):
        return fail("Not found", 404)
    return render_template("error.html", code=404, message="Page or record not found"), 404


# =====================================================================

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def migrate_old_uids():
    """Give a new UID (digits 0-6 only) to anyone enrolled with the old 0-9 Luhn UID.

    The fingerprint lives in a sensor slot, not under the UID, so it keeps working.
    The face folder and the access log are moved to the new UID. The old QR pass stops
    working (it signs the old UID), so the person's new QR must be printed again.
    """
    for p in Person.query.all():
        if uid_is_valid(p.uid):
            continue
        old = p.uid
        new = generate_uid(lambda u: Person.query.filter_by(uid=u).first() is not None)
        old_dir, new_dir = face_engine.person_dir(old), face_engine.person_dir(new)
        if os.path.isdir(old_dir):
            os.rename(old_dir, new_dir)
        AccessLog.query.filter_by(uid=old).update({"uid": new})
        p.uid = new
        p.qr_version = (p.qr_version or 1) + 1
        db.session.commit()
        print(f"  UID changed (keys 7/8/9 no longer used): {p.full_name}: {old} -> {new}"
              f"  - print the new QR pass")


with app.app_context():
    db.create_all()
    migrate_old_uids()


def discovery_responder():
    """Answers the ESP32 'where is the server?' broadcast so no IP has to be typed in the firmware.

    Request : b"BSS?<nonce>"           (nonce = 8-32 hex chars, random per request)
    Reply   : b"BSS!<port>!<sig>"
              sig = first 32 hex of HMAC-SHA256(DEVICE_KEY, "BSS-DISCOVERY:<nonce>:<laptop ip>:<port>")
    The board recomputes sig with its own DEVICE_KEY and the reply's sender IP, so only this real
    server is accepted, and a copied reply re-sent from another device fails (different IP).
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):     # Windows: no other program may share the port
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("0.0.0.0", config.DISCOVERY_PORT))
    except OSError as e:
        print(f"  WARNING: auto-discovery off (UDP {config.DISCOVERY_PORT} busy: {e})")
        return
    errors = 0
    while True:
        try:
            data, addr = sock.recvfrom(65535)           # big buffer: an oversized packet can't raise
            errors = 0
        except OSError:
            errors += 1                                 # back off only if the socket keeps failing
            if errors > 20:
                time.sleep(0.5)
            continue
        if len(data) > 64:                              # a real request is ~36 bytes
            continue
        m = re.fullmatch(rb"BSS\?([0-9a-fA-F]{8,32})", data.strip())
        if not m:
            continue
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(addr)                     # which of our IPs reaches this board
                my_ip = probe.getsockname()[0]
            msg = f"BSS-DISCOVERY:{m.group(1).decode()}:{my_ip}:{config.PORT}"
            sig = hmac.new(config.DEVICE_KEY.encode(), msg.encode(), "sha256").hexdigest()[:32]
            sock.sendto(f"BSS!{config.PORT}!{sig}".encode(), addr)
        except OSError:
            continue

if __name__ == "__main__":
    ip = get_local_ip()
    print("=" * 62)
    print("  Smart Border Security System")
    print(f"  Open on this laptop : http://localhost:{config.PORT}")
    print(f"  Laptop address      : http://{ip}:{config.PORT}")
    print(f"  ESP32 boards find this laptop automatically (UDP {config.DISCOVERY_PORT})")
    print(f"  Device key          : {config.DEVICE_KEY}")
    if config.DEVICE_KEY == "BSS-DEVICE-2026":
        print("  NOTE: device key is the public default. For a real installation set your own")
        print("        DEVICE_KEY in config.py and in both .ino files (see firmware/README.md).")
    if face_engine.MEDIAPIPE_ERROR:
        print("  WARNING: MediaPipe failed to load:", face_engine.MEDIAPIPE_ERROR)
    print("=" * 62)
    threading.Thread(target=discovery_responder, daemon=True).start()
    app.run(host=config.HOST, port=config.PORT, debug=False, threaded=True)
