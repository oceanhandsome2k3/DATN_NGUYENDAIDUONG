import tkinter as tk
from tkinter import messagebox
import threading
import time
import os
import subprocess
import cv2
import face_recognition
import numpy as np
from datetime import datetime

import adafruit_fingerprint as af

from db_utils_sqlite import (
    init_db,
    add_or_update_user,
    list_users_full,
    add_attendance_log,
)

init_db()

# ========= Lazy init fingerprint to avoid crash on startup =========
_finger_mod = None
_finger = None


def get_fingerprint_sensor():
    global _finger_mod, _finger
    if _finger_mod is None or _finger is None:
        import fingerprint_cli as fp
        _finger_mod = fp
        _finger = fp.finger
    return _finger_mod, _finger


# ===================== Face helpers =====================
def box_faces(frame_bgr):
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    locs = face_recognition.face_locations(rgb, model="hog")
    encs = face_recognition.face_encodings(rgb, locs)
    return locs, encs


# ===================== Capture 5 poses =====================
POSES = [
    "NHIN THANG",
    "QUAY TRAI NHE",
    "QUAY PHAI NHE",
    "QUAY TRAI HON",
    "QUAY PHAI HON",
]


def capture_5_face_encodings(cam_index=0):
    """
    Chụp 5 pose, trả về:
      mean_encoding: np.ndarray (128,)
      frames: list ảnh BGR đã chụp (5 tấm)
    """
    cam = cv2.VideoCapture(cam_index)
    if not cam.isOpened():
        return None, None

    encodings = []
    frames = []

    for idx, pose in enumerate(POSES, start=1):
        while True:
            ret, frame = cam.read()
            if not ret:
                continue

            frame = cv2.resize(frame, (640, 480))
            locs, encs = box_faces(frame)

            for (top, right, bottom, left) in locs:
                cv2.rectangle(frame, (left, top), (right, bottom), (0, 255, 0), 2)

            cv2.putText(frame, f"[{idx}/5] {pose}",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
            cv2.putText(frame, "SPACE: chup  |  ESC: huy",
                        (10, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

            if len(encs) == 1:
                cv2.putText(frame, "OK: 1 khuon mat",
                            (10, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            else:
                cv2.putText(frame, "Can dung 1 khuon mat ro rang",
                            (10, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

            cv2.imshow("Dang ky khuon mat (5 poses)", frame)
            key = cv2.waitKey(1) & 0xFF

            if key == 27:
                cam.release()
                cv2.destroyAllWindows()
                return None, None

            if key == ord(' ') and len(encs) == 1:
                encodings.append(encs[0])
                frames.append(frame.copy())
                time.sleep(0.4)
                break

    cam.release()
    cv2.destroyAllWindows()

    encodings = np.array(encodings)
    mean_encoding = encodings.mean(axis=0)
    return mean_encoding, frames


def save_faces_to_dataset(user_id, frames):
    """
    Lưu 5 ảnh vào dataset/<user_id>/1.jpg ... 5.jpg
    """
    user_dir = os.path.join("dataset", user_id)
    os.makedirs(user_dir, exist_ok=True)
    for i, fr in enumerate(frames, start=1):
        cv2.imwrite(os.path.join(user_dir, f"{i}.jpg"), fr)


# ===================== Save 5 shots into ONE file =====================
def safe_filename(name: str):
    """Biến tên thành filename an toàn."""
    name = name.strip().lower().replace(" ", "_")
    keep = "abcdefghijklmnopqrstuvwxyz0123456789_-"
    return "".join(c for c in name if c in keep) or "unknown"


def save_5shots_to_single_file(person_name: str, user_id: str, frames):
    """
    Lưu 5 ảnh vào MỘT file .npz:
      faces_5shots/<person_name>.npz
    Nếu trùng tên thì thêm _<user_id>.
    """
    os.makedirs("faces_5shots", exist_ok=True)

    base = safe_filename(person_name)
    path = os.path.join("faces_5shots", base + ".npz")

    if os.path.exists(path):
        path = os.path.join("faces_5shots", f"{base}_{user_id}.npz")

    np.savez_compressed(
        path,
        user_id=user_id,
        name=person_name,
        poses=np.array(POSES, dtype=object),
        images=np.array(frames, dtype=object)
    )
    return path


# ===================== Enroll Flow =====================
def enroll_user_flow_gui(parent_window):
    win = tk.Toplevel(parent_window)
    win.title("Đăng ký")
    win.geometry("380x260")
    win.resizable(False, False)

    tk.Label(win, text="Nhập mã SV (6 chữ số):", font=("Arial", 12)).pack(pady=10)
    entry = tk.Entry(win, font=("Arial", 14), justify="center")
    entry.pack(pady=5)

    tk.Label(win, text="Tên (tùy chọn):", font=("Arial", 12)).pack(pady=5)
    name_entry = tk.Entry(win, font=("Arial", 12), justify="center")
    name_entry.pack(pady=5)

    status = tk.Label(win, text="", fg="blue")
    status.pack(pady=5)

    def do_enroll():
        user_id = entry.get().strip()
        name = name_entry.get().strip() or None

        if len(user_id) != 6 or not user_id.isdigit():
            messagebox.showerror("Lỗi", "Mã SV phải đúng 6 chữ số.")
            return

        status.config(text="Đang kết nối cảm biến vân tay...")
        win.update()

        try:
            fp, finger = get_fingerprint_sensor()
        except Exception as e:
            messagebox.showerror("Lỗi vân tay", f"Không kết nối được cảm biến:\n{e}")
            return

        if finger.read_templates() != af.OK:
            messagebox.showerror("Lỗi", "Không đọc được danh sách vân tay.")
            return

        used = set(finger.templates)
        finger_id = None
        for i in range(1, 128):
            if i not in used:
                finger_id = i
                break
        if finger_id is None:
            messagebox.showerror("Lỗi", "Hết slot vân tay.")
            return

        status.config(text=f"Đặt ngón tay để đăng ký (ID {finger_id})...")
        win.update()

        ok = fp.enroll_finger(finger_id)
        if not ok:
            messagebox.showerror("Lỗi", "Đăng ký vân tay thất bại.")
            return

        status.config(text="Mở camera chụp 5 ảnh khuôn mặt...")
        win.update()

        face_encoding, frames = capture_5_face_encodings(cam_index=0)
        if face_encoding is None:
            messagebox.showerror("Lỗi", "Không lấy được khuôn mặt.")
            return

        # --- Lưu SQLite ---
        add_or_update_user(user_id, face_encoding, finger_id, name=name)

        # --- Lưu 5 ảnh vào dataset ---
        save_faces_to_dataset(user_id, frames)

        # --- Lưu 5 ảnh thành 1 file riêng theo tên ---
        file_name = name if name else user_id
        onefile_path = save_5shots_to_single_file(file_name, user_id, frames)
        print("[5SHOTS] saved:", onefile_path)

        # --- Train model ngay ---
        status.config(text="Đang train model...")
        win.update()
        try:
            subprocess.Popen(
                ["python3", "train_model.py"],
                cwd=os.path.dirname(os.path.abspath(__file__)),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as e:
            print("[TRAIN] Khong chay duoc train_model.py:", e)

        messagebox.showinfo("Thành công", f"Đăng ký thành công!\nMã SV: {user_id}")
        win.destroy()

    tk.Button(
        win,
        text="Bắt đầu đăng ký",
        font=("Arial", 12),
        command=lambda: threading.Thread(target=do_enroll, daemon=True).start()
    ).pack(pady=15)


# ===================== Attendance (GIỐNG check_loop) =====================
class AttendanceScreen(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("Điểm danh")
        self.geometry("900x600")
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self.label = tk.Label(self, text="Đang tải DB...", font=("Arial", 16))
        self.label.pack(pady=10)

        self.cam_label = tk.Label(self)
        self.cam_label.pack()

        self.running = True
        self.latest_frame_rgb = None  # để UI hiển thị

        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened():
            messagebox.showerror("Lỗi", "Không mở được camera.")
            self.running = False
            return

        threading.Thread(target=self.attendance_loop, daemon=True).start()
        self.update_camera_ui()

    def poll_fingerprint_once(self, finger):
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

    def attendance_loop(self):
        rows = list_users_full()
        if not rows:
            self.label.config(text="Database trống. Hãy đăng ký trước.")
            return

        fingerid_to_user = {}
        known_face_encodings = []
        known_face_names = []   # display name

        for uid, fid, enc, name in rows:
            if fid is not None:
                fingerid_to_user[int(fid)] = uid
            if enc is not None:
                known_face_encodings.append(enc)
                display = name if name else uid
                known_face_names.append(display)

        try:
            fp, finger = get_fingerprint_sensor()
        except Exception as e:
            self.label.config(text=f"Lỗi cảm biến vân tay: {e}")
            return

        last_log_time = {}
        COOLDOWN_SEC = 10
        frame_count = 0
        face_result = None  # (display_name, best_dist)

        self.label.config(text="Đặt vân tay hoặc đứng trước camera...")

        while self.running:
            ret, frame = self.cap.read()
            if not ret:
                continue

            frame = cv2.resize(frame, (640, 480))
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.latest_frame_rgb = rgb

            # ---- Face recognition mỗi 5 frame ----
            frame_count += 1
            if frame_count % 5 == 0 and known_face_encodings:
                boxes = face_recognition.face_locations(rgb, model="hog")
                encs = face_recognition.face_encodings(rgb, boxes)

                face_result = None
                for enc in encs:
                    dists = face_recognition.face_distance(known_face_encodings, enc)
                    best_idx = int(np.argmin(dists))
                    best_dist = float(dists[best_idx])

                    if best_dist < 0.55:
                        face_result = (known_face_names[best_idx], best_dist)
                        break

            # ---- Fingerprint polling ----
            fid, conf = self.poll_fingerprint_once(finger)
            fp_user_id = None
            if isinstance(fid, int):
                fp_user_id = fingerid_to_user.get(fid)

            # ---- Decide recognized user ----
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
                recognized_user = face_result[0]
                recognized_method = "face"
                recognized_fid = -1
                recognized_conf = 0

            # ---- Update label + log cooldown ----
            if recognized_user:
                self.label.config(text=f"✅ USER: {recognized_user} ({recognized_method})")

                now = time.time()
                last = last_log_time.get(recognized_user, 0)
                if now - last >= COOLDOWN_SEC:
                    add_attendance_log(
                        recognized_fid if recognized_fid is not None else -1,
                        recognized_user,
                        recognized_conf if recognized_conf is not None else 0,
                        method=recognized_method
                    )
                    last_log_time[recognized_user] = now
            else:
                self.label.config(text="USER: Unknown")

            time.sleep(0.01)

    def update_camera_ui(self):
        if not self.running:
            return

        if self.latest_frame_rgb is not None:
            img = cv2.resize(self.latest_frame_rgb, (800, 450))
            ppm = cv2.imencode(".ppm", img)[1].tobytes()
            photo = tk.PhotoImage(data=ppm)
            self.cam_label.configure(image=photo)
            self.cam_label.image = photo

        self.after(30, self.update_camera_ui)

    def on_close(self):
        self.running = False
        if self.cap:
            self.cap.release()
        self.destroy()


# ===================== Main Home Screen =====================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Hệ thống điểm danh")
        self.geometry("520x360")
        self.resizable(False, False)

        tk.Label(self, text="XIN CHÀO!", font=("Arial", 28, "bold")).pack(pady=30)

        tk.Button(self, text="Đăng ký", font=("Arial", 16), width=15, height=2,
                  command=lambda: enroll_user_flow_gui(self)).pack(pady=10)

        tk.Button(self, text="Điểm danh", font=("Arial", 16), width=15, height=2,
                  command=lambda: AttendanceScreen(self)).pack(pady=10)

        tk.Button(self, text="Thoát", font=("Arial", 12), width=10,
                  command=self.destroy).pack(pady=15)


if __name__ == "__main__":
    App().mainloop()