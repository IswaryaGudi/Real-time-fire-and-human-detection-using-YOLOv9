import math
import os
import threading
import time
from . import alerts, db

LEVELS = ["", "WARNING", "HIGH", "CRITICAL"]

class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.jpeg = None
        self.fires = self.humans = 0
        self.updated = 0
        self.fire_ready = False
        self.fire_seen = 0
        self.sent_rank = 0
        self.areas = []

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def status(self):
        live = time.time() - self.updated < 5
        fires, humans = (self.fires, self.humans) if live else (0, 0)
        if not live:
            text = "Camera off or loading"
        elif fires:
            text = "Fire and human detected" if humans else "Fire detected"
        else:
            text = "Human detected" if humans else "Monitoring"
        return {"text": text, "fires": fires, "humans": humans, "fire_ready": self.fire_ready}

    def snapshot(self):
        with self.lock:
            data = self.jpeg if time.time() - self.updated < 5 else None
        if not data:
            return ""
        os.makedirs("snapshots", exist_ok=True)
        name = time.strftime("%Y%m%d_%H%M%S") + ".jpg"
        with open(os.path.join("snapshots", name), "wb") as f:
            f.write(data)
        return name

    def _loop(self):
        import cv2
        from ultralytics import YOLO
        person = YOLO(os.getenv("PERSON_MODEL", "yolov9s.pt"))
        path = os.getenv("FIRE_MODEL", "models/fire.pt")
        fire = YOLO(path) if os.path.exists(path) else None
        self.fire_ready = fire is not None
        if not fire:
            print(f"WARNING: {path} not found, fire detection is OFF. Run train.py first.")
        cam = cv2.VideoCapture(int(os.getenv("CAMERA_INDEX", "0")))
        streak = 0
        while True:
            ok, frame = cam.read()
            if not ok:
                cam.release()
                time.sleep(2)
                cam = cv2.VideoCapture(int(os.getenv("CAMERA_INDEX", "0")))
                continue
            cfg = db.settings()
            people = self._draw(cv2, frame, person(frame, classes=[0], conf=float(cfg["person_conf"]),
                                verbose=False)[0], (0, 200, 0), ("person",))
            flames = []
            if fire:
                flames = self._draw(cv2, frame, fire(frame, conf=float(cfg["fire_conf"]),
                                    verbose=False)[0], (0, 0, 255), ("fire", "flame"))
            streak = streak + 1 if flames else 0
            rank, details = self._risk(frame, flames, people) if flames else (0, "")
            if flames:
                cv2.putText(frame, "RISK: " + LEVELS[rank], (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
            with self.lock:
                self.jpeg = cv2.imencode(".jpg", frame)[1].tobytes()
                self.fires, self.humans, self.updated = len(flames), len(people), time.time()
            if streak >= 3:  # 3 frames in a row, to cut false alarms
                self._alert(rank, details)

    def _risk(self, frame, flames, people):
        height, width = frame.shape[:2]
        area = sum((x2 - x1) * (y2 - y1) for x1, y1, x2, y2 in flames) / (width * height)
        now = time.time()
        self.areas = [(t, a) for t, a in self.areas if now - t < 10] + [(now, area)]
        first_time, first_area = self.areas[0]
        growing = now - first_time > 5 and area > first_area * 1.5
        def centre(box):
            return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        near = any(math.dist(centre(p), centre(f)) < width * 0.35 for p in people for f in flames)
        rank = 3 if near or (people and growing) else 2 if people or growing else 1
        details = (f"People: {len(people)}. Person near fire: {'yes' if near else 'no'}. "
                   f"Fire growing: {'yes' if growing else 'no'}.")
        return rank, details

    def _draw(self, cv2, frame, result, color, wanted):
        found = []
        for box in result.boxes:
            label = result.names[int(box.cls)].lower()
            if label not in wanted:
                continue
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(frame, f"{label} {float(box.conf):.2f}", (x1, max(20, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            found.append((x1, y1, x2, y2))
        return found

    def _alert(self, rank, details):
        now = time.time()
        if now - self.fire_seen > int(os.getenv("ALERT_COOLDOWN", "60")):
            self.sent_rank = 0  # quiet for a while, so this is a new incident
        self.fire_seen = now
        if rank <= self.sent_rank:
            return
        self.sent_rank = rank
        threading.Thread(target=alerts.send, args=(LEVELS[rank], details, self.snapshot()),
                         daemon=True).start()
