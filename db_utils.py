import pickle
import os
import time

DB_FILE = "database.pkl"


def load_db():
    """Tải database từ file, nếu không có thì trả về dict rỗng."""
    if not os.path.exists(DB_FILE):
        return {}
    try:
        with open(DB_FILE, "rb") as f:
            db = pickle.load(f)
        if not isinstance(db, dict):
            print("[DB] Cấu trúc DB không đúng, tạo DB mới.")
            return {}
        return db
    except Exception as e:
        print(f"[DB] Lỗi khi load DB: {e}")
        return {}


def save_db(db: dict):
    """Lưu database xuống file."""
    try:
        with open(DB_FILE, "wb") as f:
            pickle.dump(db, f)
        print("[DB] Đã lưu database.")
    except Exception as e:
        print(f"[DB] Lỗi khi lưu DB: {e}")


def add_or_update_user(username: str, face_encoding, finger_id: int):
    """Thêm hoặc cập nhật 1 user trong DB."""
    db = load_db()
    db[username] = {
        "face": face_encoding,
        "finger_id": finger_id,
        "created_at": time.time(),
    }
    save_db(db)
    print(f"[DB] Đã lưu user '{username}' với finger_id={finger_id}.")
