import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.db import get_conn, init_db

# Edit these two lines, then run the script
ELECTION = "Student Council Election 2026"
CANDIDATES = ["Rahul Sharma", "Priya Das", "Sneha Roy", "Arjun Sen"]

init_db()
with get_conn() as conn:
    row = conn.execute("SELECT id FROM elections WHERE title = ?",
                       (ELECTION,)).fetchone()
    if row:
        eid = row["id"]
        print("Election exists, id =", eid)
    else:
        eid = conn.execute("INSERT INTO elections (title) VALUES (?)",
                           (ELECTION,)).lastrowid
        print("Created election, id =", eid)
    for name in CANDIDATES:
        exists = conn.execute(
            "SELECT 1 FROM candidates WHERE election_id = ? AND name = ?",
            (eid, name)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO candidates (election_id, name) VALUES (?, ?)",
                (eid, name))
            print("Added", name)