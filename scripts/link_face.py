import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.db import get_conn

with get_conn() as conn:
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(users)")]
    if "face_name" not in cols:
        conn.execute("ALTER TABLE users ADD COLUMN face_name TEXT")
    conn.execute("UPDATE users SET face_name = ? WHERE voter_id = ?",
                 ("ankita", "ankita2026"))
    row = conn.execute("SELECT voter_id, face_name FROM users WHERE voter_id = ?",
                       ("ankita2026",)).fetchone()
print(dict(row))