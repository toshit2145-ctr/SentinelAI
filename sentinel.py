import os
import cv2
import time
import sqlite3
import torch
import base64
import queue
import threading
import requests
from collections import deque
from datetime import datetime
from ultralytics import YOLO

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import pygame

# ---------------- SETTINGS ----------------
MODEL_NAME = "best_ppe4.pt"
IMGSZ = 640
LOW_CONF = 0.20
CLASS_CONF = {
    "helmet": 0.30,
    "vest": 0.50,
    "no-helmet": 0.25,
    "no-vest": 0.35,
}
WINDOW = 20
MIN_HITS = 5
COOLDOWN_SEC = 20
VIOLATIONS = ["no-helmet", "no-vest"]
VLM_MODELS = ["llava-phi3:latest", "qwen2.5vl:3b"]
VLM_ON_CPU = True
CROP_SCALE = 6.0
VOICE_ON = True          # False karega toh awaaz band
# ------------------------------------------

db = sqlite3.connect("violations.db")
db.execute("""CREATE TABLE IF NOT EXISTS violations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    time TEXT,
    type TEXT,
    track_id INTEGER,
    confidence REAL,
    snapshot TEXT
)""")
try:
    db.execute("ALTER TABLE violations ADD COLUMN description TEXT")
except sqlite3.OperationalError:
    pass
db.commit()

# ---------- Voice worker (alag thread) ----------
voice_q = queue.Queue(maxsize=2)

def voice_worker():
    try:
        pygame.mixer.init()
    except Exception as e:
        print(f"[VOICE] mixer start nahi hua: {e}")
        return
    while True:
        vtype = voice_q.get()
        path = f"audio/{vtype}.mp3"
        if not os.path.exists(path):
            print(f"[VOICE] file nahi mili: {path}")
            continue
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
        except Exception as e:
            print(f"[VOICE] error: {e}")

if VOICE_ON:
    threading.Thread(target=voice_worker, daemon=True).start()
# -----------------------------------------------

# ---------- VLM worker (alag thread) ----------
vlm_q = queue.Queue(maxsize=2)

def ask_vlm(model_name, b64):
    opts = {"temperature": 0, "num_predict": 60}
    if VLM_ON_CPU:
        opts["num_gpu"] = 0
    resp = requests.post(
        "http://localhost:11434/api/generate",
        json={
            "model": model_name,
            "prompt": ("Describe the person in one sentence. "
                       "Mention their clothes and anything on their head."),
            "images": [b64],
            "stream": False,
            "keep_alive": 0,
            "options": opts,
        },
        timeout=300,
    )
    data = resp.json()
    if data.get("error"):
        raise RuntimeError(data["error"])
    return (data.get("response") or "").strip()

def vlm_worker():
    wdb = sqlite3.connect("violations.db")
    while True:
        row_id, crop_path, vtype = vlm_q.get()
        text = ""
        try:
            with open(crop_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()
            errors = []
            for m in VLM_MODELS:
                try:
                    text = ask_vlm(m, b64)
                    if text:
                        break
                except Exception as e:
                    errors.append(f"{m}: {e}")
            if not text:
                text = "(VLM fail) " + " | ".join(errors)
            elif "." in text:
                text = text[:text.rfind(".") + 1]
        except Exception as e:
            text = f"(VLM error: {e})"
        wdb.execute("UPDATE violations SET description=? WHERE id=?",
                    (text, row_id))
        wdb.commit()
        print(f"[VLM] {vtype}: {text}")

threading.Thread(target=vlm_worker, daemon=True).start()
# -----------------------------------------------

def crop_around(frame, box, scale):
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    w, h = (x2 - x1) * scale, (y2 - y1) * scale
    H, W = frame.shape[:2]
    nx1, ny1 = max(0, int(cx - w / 2)), max(0, int(cy - h / 2))
    nx2, ny2 = min(W, int(cx + w / 2)), min(H, int(cy + h / 2))
    return frame[ny1:ny2, nx1:nx2]

model = YOLO(MODEL_NAME)
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

history = {v: deque(maxlen=WINDOW) for v in VIOLATIONS}
last_logged = {v: 0 for v in VIOLATIONS}
prev_time = time.time()
total_logged = 0

while True:
    ret, frame = cap.read()
    if not ret:
        print("Camera nahi mila")
        break

    results = model.track(frame, device=0, imgsz=IMGSZ, conf=LOW_CONF,
                          persist=True, tracker="bytetrack.yaml",
                          agnostic_nms=True, verbose=False)
    r = results[0]

    if r.boxes is not None and len(r.boxes) > 0:
        keep = [float(cf) >= CLASS_CONF.get(model.names[int(c)], 0.5)
                for c, cf in zip(r.boxes.cls, r.boxes.conf)]
        r.boxes = r.boxes[torch.tensor(keep, dtype=torch.bool)]

    annotated = r.plot()

    found = {}
    if r.boxes is not None and len(r.boxes) > 0:
        clss = r.boxes.cls.int().tolist()
        confs = r.boxes.conf.tolist()
        boxes = r.boxes.xyxy.tolist()
        ids = r.boxes.id.int().tolist() if r.boxes.id is not None else [0] * len(clss)
        for tid, c, cf, bx in zip(ids, clss, confs, boxes):
            name = model.names[c]
            if name in VIOLATIONS:
                found[name] = (tid, cf, bx)

    for v in VIOLATIONS:
        history[v].append(1 if v in found else 0)
        hits = sum(history[v])

        if hits >= MIN_HITS and v in found:
            now_t = time.time()
            if now_t - last_logged[v] > COOLDOWN_SEC:
                last_logged[v] = now_t
                tid, cf, bx = found[v]
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                fname = f"snapshots/{v}_{int(now_t)}.jpg"
                cropname = f"snapshots/crop_{v}_{int(now_t)}.jpg"
                cv2.imwrite(fname, annotated)
                cv2.imwrite(cropname, crop_around(frame, bx, CROP_SCALE))
                cur = db.execute(
                    "INSERT INTO violations (time, type, track_id, confidence, snapshot) VALUES (?,?,?,?,?)",
                    (ts, v, tid, round(cf, 2), fname))
                db.commit()
                total_logged += 1
                print(f"[VIOLATION] {ts} | {v} | hits {hits}/{WINDOW} | conf {cf:.2f}")

                if VOICE_ON:
                    try:
                        voice_q.put_nowait(v)
                    except queue.Full:
                        pass
                try:
                    vlm_q.put_nowait((cur.lastrowid, cropname, v))
                except queue.Full:
                    pass

    now = time.time()
    fps = 1 / (now - prev_time)
    prev_time = now
    status = " ".join(f"{v}:{sum(history[v])}" for v in VIOLATIONS)
    cv2.putText(annotated, f"FPS: {fps:.0f} | Violations: {total_logged}",
                (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
    cv2.putText(annotated, status, (10, 60),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 2)

    cv2.imshow("SentinelAI - Phase 5", annotated)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()
db.close()