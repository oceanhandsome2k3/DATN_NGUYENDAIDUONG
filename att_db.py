import sqlite3
from contextlib import closing

DB_PATH = "attendance.db"


def init_db():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        c = conn.cursor()
        # Bảng user
        c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            name TEXT,
            finger_id INTEGER,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """)
        # Bảng điểm danh
        c.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            method TEXT,  -- 'face' hoặc 'finger'
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """)
        conn.commit()


def upsert_user(user_id, name=None, finger_id=None):
    """Thêm/cập nhật user trong bảng users."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        c = conn.cursor()
        # lấy user cũ nếu có
        c.execute("SELECT user_id, name, finger_id FROM users WHERE user_id = ?", (user_id,))
        row = c.fetchone()
        if row:
            old_name, old_fid = row[1], row[2]
            name = name if name is not None else old_name
            finger_id = finger_id if finger_id is not None else old_fid
        c.execute("""
            INSERT INTO users (user_id, name, finger_id)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET name=excluded.name, finger_id=excluded.finger_id
        """, (user_id, name, finger_id))
        conn.commit()


def log_attendance(user_id, method):
    """Ghi 1 dòng điểm danh."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        c = conn.cursor()
        c.execute("""
            INSERT INTO attendance (user_id, method)
            VALUES (?, ?)
        """, (user_id, method))
        conn.commit()


def get_recent_attendance(limit=50):
    """Lấy các dòng điểm danh mới nhất, join với tên user."""
    with closing(sqlite3.connect(DB_PATH)) as conn:
        c = conn.cursor()
        c.execute("""
            SELECT a.id, a.timestamp, a.method, a.user_id, u.name
            FROM attendance a
            LEFT JOIN users u ON a.user_id = u.user_id
            ORDER BY a.timestamp DESC
            LIMIT ?
        """, (limit,))
        return c.fetchall()


def get_all_users():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        c = conn.cursor()
        c.execute("SELECT user_id, name, finger_id, created_at FROM users ORDER BY user_id")
        return c.fetchall()


def set_user_name(user_id, name):
    upsert_user(user_id, name=name)
