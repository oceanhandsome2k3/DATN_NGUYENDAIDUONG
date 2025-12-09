#! /usr/bin/python3
import time
import cv2
import face_recognition
import numpy as np
import adafruit_fingerprint

from fingerprint_cli import finger, enroll_finger   # dùng file fingerprint_cli của bạn
# ĐỔI sang SQLite utils (không dùng pickle nữa)
from db_utils_sqlite import init_db, add_or_update_user
from att_db import upsert_user  # nếu att_db của bạn đang ghi SQLite thì giữ

# ================== FINGERPRINT ==================

def find_free_finger_id():
    """
    Tìm 1 ID vân tay trống (slot 1–127) trên cảm biến.
    Dùng finger.read_templates() để lấy danh sách ID đã dùng.
    """
    print("[FINGERPRINT] Đang đọc danh sách ID đã đăng ký...")
    if finger.read_templates() != adafruit_fingerprint.OK:
        print("[FINGERPRINT] Không đọc được templates, bạn có thể phải nhập ID bằng tay.")
        return None

    used_ids = set(finger.templates)
    print("[FINGERPRINT] Đã dùng các ID:", used_ids)

    for i in range(1, 128):
        if i not in used_ids:
            print(f"[FINGERPRINT] Tìm được ID trống: {i}")
            return i

    print("[FINGERPRINT] Không còn ID trống (1–127).")
    return None


# ================== FACE (5 poses) ==================

POSES = [
    "NHIN THANG",
    "QUAY TRAI NHE",
    "QUAY PHAI NHE",
    "QUAY TRAI HON",
    "QUAY PHAI HON",
]

def capture_5_face_encodings(cam_index=0):
    """
    Chụp 5 ảnh khuôn mặt theo pose trong POSES.
    Nhấn SPACE để chụp từng pose, ESC để hủy.
    Trả về face_encoding trung bình (np.ndarray shape (128,))
    """
    cam = cv2.VideoCapture(cam_index)
    if not cam.isOpened():
        print("[FACE] Không mở được camera.")
        return None

    encodings = []
    print("[FACE] Bắt đầu chụp 5 ảnh khuôn mặt (SPACE để chụp, ESC để hủy).")

    for idx, pose in enumerate(POSES, start=1):
        print(f"[FACE] Pose {idx}/5: {pose}")

        while True:
            ret, frame = cam.read()
            if not ret:
                continue

            # giảm size cho nhẹ Pi
            frame = cv2.resize(frame, (640, 480))
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            boxes = face_recognition.face_locations(rgb, model="hog")

            # Overlay hướng dẫn
            cv2.putText(frame, f"[{idx}/5] {pose}",
                        (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0,255,0), 2)
            cv2.putText(frame, "SPACE: chup  |  ESC: huy",
                        (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,0,255), 2)

            if len(boxes) == 1:
                cv2.putText(frame, "OK: 1 khuon mat",
                            (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2)
            else:
                cv2.putText(frame, "Can dung 1 khuon mat ro rang",
                            (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,0,255), 2)

            cv2.imshow("Enroll Face (5 poses)", frame)
            key = cv2.waitKey(1) & 0xFF

            # ESC -> hủy
            if key == 27:
                print("[FACE] Hủy đăng ký khuôn mặt.")
                cam.release()
                cv2.destroyAllWindows()
                return None

            # SPACE -> chụp nếu có đúng 1 mặt
            if key == ord(' ') and len(boxes) == 1:
                encs = face_recognition.face_encodings(rgb, boxes)
                if len(encs) == 0:
                    print("[FACE] Không lấy được encoding, thử lại...")
                    continue

                encodings.append(encs[0])
                print(f"[FACE] Đã chụp pose {idx}: {pose}")
                time.sleep(0.4)
                break

    cam.release()
    cv2.destroyAllWindows()

    # Trung bình 5 encoding
    encodings = np.array(encodings)
    mean_encoding = encodings.mean(axis=0)
    print("[FACE] Hoàn tất 5 ảnh. Đã tạo encoding trung bình.")
    return mean_encoding


# ================== MAIN ==================

def main():
    print("===== ENROLL USER (VAN TAY + KHUON MAT 5 ANH) =====")

    # init SQLite
    init_db()

    # --- Nhập ID người dùng (6 chữ số) ---
    while True:
        user_id = input("Nhập ID người dùng (6 chữ số): ").strip()
        if len(user_id) != 6 or not user_id.isdigit():
            print("[ERROR] ID người dùng phải gồm đúng 6 chữ số. Vui lòng nhập lại.")
            continue
        break

    # --- Chọn finger_id ---
    print("\nChọn kiểu chọn ID vân tay:")
    print("1. Tự động tìm ID trống (khuyên dùng)")
    print("2. Tự nhập ID (1–127)")
    choice = input("Lựa chọn (1/2) [mặc định: 1]: ").strip()

    if choice == "2":
        try:
            finger_id = int(input("Nhập ID vân tay (1–127): "))
            if not (1 <= finger_id <= 127):
                print("[FINGERPRINT] ID ngoài khoảng 1–127.")
                return
        except ValueError:
            print("[FINGERPRINT] ID không hợp lệ.")
            return
    else:
        finger_id = find_free_finger_id()
        if finger_id is None:
            print("[ERROR] Không tìm được ID trống, dừng.")
            return

    # --- Đăng ký vân tay ---
    print(f"\n[FINGERPRINT] Bắt đầu ENROLL vào ID {finger_id}")
    ok = enroll_finger(finger_id)
    if not ok:
        print("[ERROR] Đăng ký vân tay thất bại, dừng.")
        return
    print("[FINGERPRINT] Đăng ký vân tay thành công!")

    # --- Đăng ký khuôn mặt (5 ảnh trái/phải) ---
    print("\n[FACE] Bắt đầu đăng ký khuôn mặt (5 ảnh)...")
    face_encoding = capture_5_face_encodings()
    if face_encoding is None:
        print("[ERROR] Không đăng ký được khuôn mặt, dừng.")
        return

    # --- Lưu vào SQLite ---
    add_or_update_user(user_id, face_encoding, finger_id)
    # nếu bạn muốn đồng bộ thêm bảng users trong att_db thì giữ
    upsert_user(user_id, name=None, finger_id=finger_id)

    print("\n===== HOÀN TẤT =====")
    print(f"User ID: {user_id}")
    print(f"finger_id: {finger_id}")
    print("Dữ liệu đã được lưu vào SQLite (attendance.db).")


if __name__ == "__main__":
    main()
