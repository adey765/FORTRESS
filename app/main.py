import os
import re
import secrets
import sqlite3
import time

import bcrypt
from flask import (Flask, flash, redirect, render_template, request,
                   session, url_for)
from flask_wtf.csrf import CSRFProtect

from app.audit import log_event, verify_chain
from app.db import get_conn, init_db
from app.face import verify_face

app = Flask(__name__)
# Dev only: random key each start. Later move to .env
app.config["SECRET_KEY"] = os.environ.get("FORTRESS_SECRET") or secrets.token_hex(32)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
CSRFProtect(app)
init_db()

VOTER_ID_RE = re.compile(r"^[A-Za-z0-9]{6,20}$")

REASON_TEXT = {
    "LOW_BRIGHTNESS": "Image too dark. Add more light.",
    "TOO_BRIGHT": "Image too bright. Reduce direct light.",
    "LOW_CONTRAST": "Image contrast too low.",
    "IMAGE_TOO_BLURRY": "Image is blurry. Hold still.",
    "FACE_TOO_SMALL": "Face too small. Move closer.",
    "FACE_NOT_CENTERED": "Face not centered. Move to the middle.",
}
STATUS_TEXT = {
    "NO_FACE": "No face detected.",
    "MULTIPLE_FACES": "More than one face in view.",
    "NO_CAMERA": "Camera could not be opened.",
    "MISMATCH": "Face did not match this account.",
    "MODEL_TAMPERED": "Model integrity check failed.",
    "RECAPTURE_REQUIRED": "Recapture required.",
}


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        voter_id = request.form.get("voter_id", "").strip()
        name = request.form.get("full_name", "").strip()
        pw = request.form.get("password", "")
        if not VOTER_ID_RE.match(voter_id):
            flash("Voter ID must be 6-20 letters/digits.")
        elif not (2 <= len(name) <= 80):
            flash("Name must be 2-80 characters.")
        elif len(pw) < 10:
            flash("Password must be at least 10 characters.")
        else:
            hashed = bcrypt.hashpw(pw.encode(), bcrypt.gensalt())
            try:
                with get_conn() as conn:
                    conn.execute(
                        "INSERT INTO users (voter_id, full_name, password_hash)"
                        " VALUES (?, ?, ?)",
                        (voter_id, name, hashed),
                    )
                flash("Registered. Please log in.")
                return redirect(url_for("login"))
            except Exception:
                flash("Could not register (ID may already exist).")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        voter_id = request.form.get("voter_id", "").strip()
        pw = request.form.get("password", "")
        with get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE voter_id = ?", (voter_id,)
            ).fetchone()
        if row and bcrypt.checkpw(pw.encode(), row["password_hash"]):
            session.clear()  # prevents session fixation
            session["user_id"] = row["id"]
            session["role"] = row["role"]
            log_event("LOGIN_OK", f"user_id={row['id']}")
            if row["face_name"]:
                return redirect(url_for("face_verify"))
            return redirect(url_for("dashboard"))
        log_event("LOGIN_FAIL", f"voter_id={voter_id[:20]}")
        flash("Invalid voter ID or password.")
    return render_template("login.html")


def face_ok():
    t = session.get("face_ok_at")
    return t is not None and time.time() - t < 300


@app.route("/face-verify", methods=["GET", "POST"])
def face_verify():
    if "user_id" not in session:
        return redirect(url_for("login"))
    with get_conn() as conn:
        u = conn.execute(
            "SELECT face_name FROM users WHERE id = ?",
            (session["user_id"],),
        ).fetchone()
    if not u["face_name"]:
        flash("No face enrolled for this account.")
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        status, codes = verify_face(u["face_name"])
        if status == "MATCH":
            session["face_ok_at"] = time.time()
            log_event("FACE_OK", f"user_id={session['user_id']}")
            flash("Face verified. You may vote.")
            return redirect(url_for("dashboard"))
        log_event("FACE_FAIL",
                  f"user_id={session['user_id']} reason={status}"
                  f" codes={','.join(codes)}")
        parts = [STATUS_TEXT.get(status, status)]
        parts += [REASON_TEXT.get(c, c) for c in codes]
        flash("Face verification failed. " + " ".join(parts))
    return render_template("face_verify.html")


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))
    with get_conn() as conn:
        row = conn.execute(
            "SELECT full_name, voter_id, role FROM users WHERE id = ?",
            (session["user_id"],),
        ).fetchone()
        elections = conn.execute(
            "SELECT id, title, is_open FROM elections ORDER BY id DESC"
        ).fetchall()
    return render_template("dashboard.html", user=row, elections=elections)


@app.route("/vote/<int:election_id>", methods=["GET", "POST"])
def vote(election_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    if not face_ok():
        flash("Face verification required before voting.")
        return redirect(url_for("face_verify"))
    with get_conn() as conn:
        election = conn.execute(
            "SELECT id, title FROM elections WHERE id = ? AND is_open = 1",
            (election_id,),
        ).fetchone()
        candidates = conn.execute(
            "SELECT id, name FROM candidates WHERE election_id = ?",
            (election_id,),
        ).fetchall()
    if not election:
        flash("Election not found or closed.")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        try:
            candidate_id = int(request.form.get("candidate_id", ""))
        except ValueError:
            flash("Please choose a candidate.")
            return render_template("vote.html", election=election,
                                   candidates=candidates)
        if candidate_id not in [c["id"] for c in candidates]:
            flash("Invalid candidate.")
            return render_template("vote.html", election=election,
                                   candidates=candidates)
        conn = get_conn()
        try:
            with conn:  # one transaction: both inserts or neither
                conn.execute(
                    "INSERT INTO voter_status (election_id, user_id)"
                    " VALUES (?, ?)",
                    (election_id, session["user_id"]),
                )
                conn.execute(
                    "INSERT INTO ballots (election_id, candidate_id)"
                    " VALUES (?, ?)",
                    (election_id, candidate_id),
                )
            flash("Vote recorded. Thank you.")
            # no user_id here on purpose (ballot secrecy)
            log_event("VOTE_CAST", f"election={election_id}")
        except sqlite3.IntegrityError:
            flash("BLOCKED: you have already voted in this election.")
            log_event("VOTE_BLOCKED",
                      f"election={election_id} user_id={session['user_id']}")
        finally:
            conn.close()
        session.pop("face_ok_at", None)  # face permission is single-use
        return redirect(url_for("dashboard"))

    return render_template("vote.html", election=election,
                           candidates=candidates)


@app.route("/results/<int:election_id>")
def results(election_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    with get_conn() as conn:
        election = conn.execute(
            "SELECT id, title, is_open FROM elections WHERE id = ?",
            (election_id,),
        ).fetchone()
        if not election:
            flash("Election not found.")
            return redirect(url_for("dashboard"))
        if election["is_open"] and session.get("role") != "admin":
            flash("Results are visible after the election closes.")
            return redirect(url_for("dashboard"))
        rows = conn.execute(
            "SELECT c.name AS name, COUNT(b.id) AS votes"
            " FROM candidates c LEFT JOIN ballots b"
            " ON b.candidate_id = c.id AND b.election_id = c.election_id"
            " WHERE c.election_id = ? GROUP BY c.id ORDER BY votes DESC",
            (election_id,),
        ).fetchall()
        voters = conn.execute(
            "SELECT COUNT(*) FROM voter_status WHERE election_id = ?",
            (election_id,),
        ).fetchone()[0]
        registered = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'voter'"
        ).fetchone()[0]
    total = sum(r["votes"] for r in rows)
    return render_template("results.html", election=election, rows=rows,
                           total=total, voters=voters, registered=registered)


@app.route("/admin/election/<int:election_id>/toggle", methods=["POST"])
def toggle_election(election_id):
    if session.get("role") != "admin":
        flash("Admins only.")
        return redirect(url_for("dashboard"))
    with get_conn() as conn:
        row = conn.execute(
            "SELECT is_open FROM elections WHERE id = ?", (election_id,)
        ).fetchone()
        if not row:
            flash("Election not found.")
            return redirect(url_for("dashboard"))
        new_state = 0 if row["is_open"] else 1
        conn.execute("UPDATE elections SET is_open = ? WHERE id = ?",
                     (new_state, election_id))
    log_event("ELECTION_OPENED" if new_state else "ELECTION_CLOSED",
              f"election={election_id} admin={session['user_id']}")
    flash("Election opened." if new_state else "Election closed.")
    return redirect(url_for("dashboard"))


@app.route("/admin/integrity")
def integrity():
    if session.get("role") != "admin":
        flash("Admins only.")
        return redirect(url_for("dashboard"))
    ok, bad_id = verify_chain()
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    return render_template("integrity.html", ok=ok, bad_id=bad_id, count=count)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))