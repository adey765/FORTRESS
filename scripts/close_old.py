import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.db import get_conn

OLD = ("Test election", "Ballot test", "Demo Election")
with get_conn() as conn:
    for title in OLD:
        conn.execute("UPDATE elections SET is_open = 0 WHERE title = ?", (title,))
    rows = conn.execute("SELECT id, title, is_open FROM elections").fetchall()
for r in rows:
    print(dict(r))