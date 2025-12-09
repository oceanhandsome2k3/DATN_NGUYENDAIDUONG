# check_loop.py  (SQLite version - match your schema)

import time
import pickle
import sqlite3
from datetime import datetime

import cv2
import face_recognition
import numpy as np
import adafruit_fingerprint as af

from fingerprint_cli import finger  # object finger đã init UART
from db_utils_sqlite import init_db, add_attendance_log


# =========================
# SQL CONFIG (schema thật của bạn)
# =========================
DB_PATH = "attendance.db"
USERS_TABLE = "users"


def get_conn():
    return sqlite3.connect(DB_PATH)


def load_user_db_from_sqlite():
    """
    Đọc users từ SQLite theo schema của bạn:
    users(user_id TEXT PRIMARY KEY, name TEXT, finger_id INTEGER, face_encoding BLOB, created_at ...)
    Trả về:
      fingerid_to_user: dict[int -> user_id]
      known_face_encodings: list[np.ndarray]
      known_face_names: list[str]  (display name: name nếu có, else user_id)
    """
    fingerid_to_user = {}
    known_face_encodings = []
    known_face_names = []

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(f"SELECT user_id, name, finger_id, face_encoding FROM {USERS_TABLE}")
        rows = cur.fetchall()

    for user_id, name, fid, face_blob in rows:
        # map vân tay
        if fid is not None:
            fingerid_to_user[int(fid)] = user_id

        # map khuôn mặt
        if face_blob is not None:
            try:
                enc = pickle.loads(face_blob)
                known_face_encodings.append(enc)
                display = name if name else user_id
                known_face_names.append(display)
            except Exception as e:
                print(f"[DB] Loi decode face_encoding cua {user_id}: {e}")

    print(f"[DB] Loaded {len(fingerid_to_user)} users co finger_id")
    print(f"[DB] Loaded {len(known_face_names)} users co face_encoding")
    return fingerid_to_user, known_face_encodings, known_face_names


# =========================
# FINGERPRINT polling (không block)
# =========================
def poll_fingerprint_once():
    """
    Poll 1 lần:
    - Nếu chưa đặt tay: return (None, None)
    - Nếu có vân tay và match: return (fid, conf)
    - Nếu không match: return ("NOTFOUND", None)
    """
    i = finger.get_image()
    if i == af.NOFINGER:
        return None, None
    if i != af.OK:
        return None, None

    i = finger.image_2_tz(1)
    if i != af.OK:
        return None, None

    i = finger.finger_fast_search()
    if i == af.OK:
        return finger.finger_id, finger.confidence
    if i == af.NOTFOUND:
        return "NOTFOUND", None

    return None, None


# =========================
# MAIN LOOP
# =========================
def main():
    init_db()

    fingerid_to_user, known_face_encodings, known_face_names = load_user_db_from_sqlite()

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Khong mo duoc camera")

    last_log_time = {}  # user_id -> last_ts
    COOLDOWN_SEC = 10   # tránh log spam 1 người liên tục

    frame_count = 0
    face_result = None  # (display_name, distance)

    print("===== CHECK LOOP (FACE + FINGERPRINT, SQLITE) =====")
    print("Nhan Q de thoat")

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        frame = cv2.resize(frame, (640, 480))
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # ---- Face recognition mỗi vài frame cho nhẹ Pi ----
        frame_count += 1
        if frame_count % 5 == 0 and known_face_encodings:
            boxes = face_recognition.face_locations(rgb, model="hog")
            encs = face_recognition.face_encodings(rgb, boxes)

            face_result = None
            for enc in encs:
                dists = face_recognition.face_distance(known_face_encodings, enc)
                best_idx = int(np.argmin(dists))
                best_dist = float(dists[best_idx])

                # ngưỡng nhận diện
                if best_dist < 0.5:
                    face_result = (known_face_names[best_idx], best_dist)
                    break

        # ---- Fingerprint polling ----
        fid, conf = poll_fingerprint_once()
        fp_user_id = None
        if isinstance(fid, int):
            fp_user_id = fingerid_to_user.get(fid)  # user_id thật

        # ---- Quyết định user nhận diện ----
        recognized_user = None
        recognized_method = None
        recognized_fid = None
        recognized_conf = None

        if fp_user_id:
            recognized_user = fp_user_id
            recognized_method = "fingerprint"
            recognized_fid = fid
            recognized_conf = conf
        elif face_result:
            recognized_user = face_result[0]  # display name (name hoặc user_id)
            recognized_method = "face"
            recognized_fid = -1
            recognized_conf = 0

        # ---- Overlay UI ----
        if recognized_user:
            cv2.putText(frame, f"USER: {recognized_user} ({recognized_method})",
                        (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
        else:
            cv2.putText(frame, "USER: Unknown",
                        (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)

        cv2.imshow("Attendance Check", frame)

        # ---- Log SQLite nếu cần ----
        if recognized_user:
            now = time.time()
            last = last_log_time.get(recognized_user, 0)
            if now - last >= COOLDOWN_SEC:
                add_attendance_log(
                    recognized_fid if recognized_fid is not None else -1,
                    recognized_user,  # lưu user_id/display
                    recognized_conf if recognized_conf is not None else 0,
                    method=recognized_method
                )
                print(f"[LOG] {datetime.now().isoformat(timespec='seconds')} "
                      f"{recognized_user} via {recognized_method}")
                last_log_time[recognized_user] = now

        key = cv2.waitKey(1) & 0xFF
        if key in (ord('q'), ord('Q')):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
