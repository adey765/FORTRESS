import hashlib
import json
import time
from collections import Counter
from pathlib import Path

import cv2

from app.quality import face_issues, frame_issues

ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models" / "fisherface"
SIZE = (100, 100)
CAMERA_INDEX = 1  # change after running find_camera.py
_cache = {}


def _load():
    if not _cache:
        folder = sorted(p for p in MODEL_DIR.iterdir() if p.is_dir())[-1]
        meta = json.loads((folder / "metadata.json").read_text())
        path = folder / "fisherface.xml"
        if hashlib.sha256(path.read_bytes()).hexdigest() != meta["model_sha256"]:
            raise RuntimeError("MODEL_TAMPERED")
        model = cv2.face.FisherFaceRecognizer_create()
        model.read(str(path))
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        _cache.update(model=model, meta=meta, cascade=cascade)
    return _cache


def verify_face(expected_name, samples_needed=5, timeout=12):
    """Returns (status, reason_codes).
    status: MATCH, MISMATCH, RECAPTURE_REQUIRED, NO_FACE,
            MULTIPLE_FACES, NO_CAMERA, MODEL_TAMPERED"""
    try:
        c = _load()
    except RuntimeError:
        return "MODEL_TAMPERED", []
    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
    if not cap.isOpened():
        return "NO_CAMERA", []
    names, threshold = c["meta"]["people"], c["meta"]["threshold"]
    hits, total, multi = 0, 0, 0
    issues = Counter()
    try:
        for _ in range(10):  # camera warm-up
            cap.read()
        end = time.time() + timeout
        while time.time() < end and total < samples_needed:
            ok, frame = cap.read()
            if not ok:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = c["cascade"].detectMultiScale(
                gray, 1.2, 5, minSize=(80, 80))
            if len(faces) == 0:
                issues.update(frame_issues(gray))
                continue
            if len(faces) > 1:
                multi += 1
                continue
            rect = faces[0]
            problems = face_issues(gray, rect)
            if problems:
                issues.update(problems)
                continue
            x, y, w, h = rect
            face = cv2.equalizeHist(cv2.resize(gray[y:y + h, x:x + w], SIZE))
            label, dist = c["model"].predict(face)
            total += 1
            if names[label] == expected_name and dist <= threshold:
                hits += 1
    finally:
        cap.release()
    if total < samples_needed:
        if issues:
            codes = [k for k, _ in issues.most_common(3)]
            return "RECAPTURE_REQUIRED", codes
        if multi:
            return "MULTIPLE_FACES", []
        return "NO_FACE", []
    if hits >= samples_needed - 1:
        return "MATCH", []
    return "MISMATCH", []