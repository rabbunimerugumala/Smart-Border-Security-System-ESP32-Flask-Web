"""utils/face_engine.py - Face capture + matching with Google MediaPipe and OpenCV LBPH.

Pipeline (same for enrollment and verification):
  1. MediaPipe Face Mesh finds the face and 468 landmarks (free, runs offline on CPU).
  2. Quality checks: exactly one face, close enough, looking straight, enough light.
  3. Alignment: rotate/scale so both eyes sit at fixed positions -> 160x160 grey crop,
     contrast-normalised with CLAHE. Alignment is what makes LBPH reliable.
  4. Matching: OpenCV LBPH. The live face must be (a) close to the claimed person's
     samples (distance < FACE_THRESHOLD) and (b) closer to them than to anyone else
     enrolled. Rule (b) stops look-alikes once more than one person is enrolled.
"""

import base64
import os
import threading

import cv2
import numpy as np

import config

try:
    import mediapipe as mp
    _mesh = mp.solutions.face_mesh.FaceMesh(
        static_image_mode=True, max_num_faces=2, refine_landmarks=False,
        min_detection_confidence=0.5)
except Exception as exc:  # pragma: no cover - shown clearly at startup instead
    _mesh = None
    MEDIAPIPE_ERROR = str(exc)
else:
    MEDIAPIPE_ERROR = None

_lock = threading.Lock()       # MediaPipe graphs are not thread-safe
FACE_SIZE = 160
_clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

# Landmark indices (MediaPipe Face Mesh)
_EYE_A = (33, 133)     # eye on the left side of the image
_EYE_B = (362, 263)    # eye on the right side of the image
_NOSE_TIP = 1


class FaceError(Exception):
    """Raised with a user-friendly message when a frame cannot be used."""


def decode_image(data_url: str):
    try:
        if "," in data_url:
            data_url = data_url.split(",", 1)[1]
        arr = np.frombuffer(base64.b64decode(data_url), dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception:
        return None


def _landmarks(img):
    if _mesh is None:
        raise FaceError("MediaPipe not available: " + str(MEDIAPIPE_ERROR))
    h, w = img.shape[:2]
    with _lock:
        res = _mesh.process(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    faces = res.multi_face_landmarks or []
    if not faces:
        raise FaceError("No face detected")
    if len(faces) > 1:
        raise FaceError("More than one face in frame")
    return np.array([(p.x * w, p.y * h) for p in faces[0].landmark], dtype=np.float32)


def extract(img):
    """Return (aligned_gray_160, colour_photo_crop) or raise FaceError."""
    if img is None:
        raise FaceError("Invalid image")
    h, w = img.shape[:2]
    pts = _landmarks(img)
    x0, y0 = pts.min(axis=0)
    x1, y1 = pts.max(axis=0)
    if (x1 - x0) < 0.18 * w:
        raise FaceError("Move closer to the camera")

    eye_a = pts[list(_EYE_A)].mean(axis=0)
    eye_b = pts[list(_EYE_B)].mean(axis=0)
    eye_dist = float(np.linalg.norm(eye_b - eye_a))
    mid = (eye_a + eye_b) / 2
    if abs(pts[_NOSE_TIP][0] - mid[0]) / max(eye_dist, 1) > 0.35:
        raise FaceError("Look straight at the camera")

    gray_full = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    region = gray_full[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)]
    if region.size == 0 or region.mean() < 45:
        raise FaceError("Too dark - improve lighting")

    # Align: eyes horizontal, inter-eye distance = 42% of crop, eyes at 38% height
    angle = float(np.degrees(np.arctan2(eye_b[1] - eye_a[1], eye_b[0] - eye_a[0])))
    scale = (0.42 * FACE_SIZE) / max(eye_dist, 1)
    M = cv2.getRotationMatrix2D((float(mid[0]), float(mid[1])), angle, scale)
    M[0, 2] += FACE_SIZE * 0.5 - mid[0]
    M[1, 2] += FACE_SIZE * 0.38 - mid[1]
    aligned = cv2.warpAffine(gray_full, M, (FACE_SIZE, FACE_SIZE),
                             flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    aligned = _clahe.apply(aligned)

    # Colour passport-style photo (square, with margin) for the pass card
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    side = max(x1 - x0, y1 - y0) * 1.45
    sx0, sy0 = int(max(0, cx - side / 2)), int(max(0, cy - side / 2))
    sx1, sy1 = int(min(w, cx + side / 2)), int(min(h, cy + side / 2))
    photo = cv2.resize(img[sy0:sy1, sx0:sx1], (300, 300))
    return aligned, photo


# ---------------- storage ----------------

def person_dir(uid):
    return os.path.join(config.FACES_DIR, uid)


def photo_path(uid):
    return os.path.join(person_dir(uid), "photo.jpg")


def save_enrollment(uid, data_urls):
    """Process enrollment frames. Returns (saved_count, list_of_problems)."""
    crops, photo, problems = [], None, []
    for i, d in enumerate(data_urls):
        try:
            aligned, ph = extract(decode_image(d))
            crops.append(aligned)
            if photo is None:
                photo = ph
        except FaceError as e:
            problems.append(f"Frame {i + 1}: {e}")
    if len(crops) < config.FACE_MIN_SAMPLES:
        return 0, problems
    folder = person_dir(uid)
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):                     # replace any older samples
        os.remove(os.path.join(folder, f))
    for i, c in enumerate(crops):
        cv2.imwrite(os.path.join(folder, f"s{i}.png"), c)
    cv2.imwrite(photo_path(uid), photo)
    return len(crops), problems


def delete_person(uid):
    folder = person_dir(uid)
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            os.remove(os.path.join(folder, f))
        os.rmdir(folder)


def _load_samples(uid):
    folder = person_dir(uid)
    if not os.path.isdir(folder):
        return []
    out = []
    for f in sorted(os.listdir(folder)):
        if f.startswith("s") and f.endswith(".png"):
            img = cv2.imread(os.path.join(folder, f), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                out.append(img)
    return out


def _train(samples_by_label):
    images, labels = [], []
    for label, imgs in samples_by_label.items():
        images += imgs
        labels += [label] * len(imgs)
    model = cv2.face.LBPHFaceRecognizer_create(radius=1, neighbors=8, grid_x=8, grid_y=8)
    model.train(images, np.array(labels, dtype=np.int32))
    return model


# ---------------- verification ----------------

def verify(claimed_uid, data_urls, all_uids):
    """1:1 + 1:N check. Returns dict(ok, score, message)."""
    live, problems = [], []
    for d in data_urls:
        try:
            live.append(extract(decode_image(d))[0])
        except FaceError as e:
            problems.append(str(e))
    if not live:
        return {"ok": False, "score": None,
                "message": problems[0] if problems else "No face detected"}

    own = _load_samples(claimed_uid)
    if not own:
        return {"ok": False, "score": None, "message": "No enrolled face for this UID"}

    # 1:1 distance against the claimed person (median over the live frames)
    claim_model = _train({0: own})
    score = float(np.median([claim_model.predict(f)[1] for f in live]))

    # 1:N - is anybody else an even closer match?
    others = {}
    for idx, uid in enumerate(u for u in all_uids if u != claimed_uid):
        s = _load_samples(uid)
        if s:
            others[idx + 1] = s
    closer_other = False
    if others:
        others[0] = own
        nearest = [_train(others).predict(f) for f in live]
        votes_other = sum(1 for lbl, dist in nearest if lbl != 0 and dist < score)
        closer_other = votes_other > len(live) / 2

    if score >= config.FACE_THRESHOLD:
        return {"ok": False, "score": round(score, 1), "message": "Face does not match"}
    if closer_other:
        return {"ok": False, "score": round(score, 1),
                "message": "Face matches a different enrolled person"}
    return {"ok": True, "score": round(score, 1), "message": "Face matched"}
