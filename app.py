import csv
import io
import os
import secrets
import sqlite3
import time
from functools import wraps

import bcrypt
from dotenv import load_dotenv
from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template,
                   request, send_from_directory, session, url_for)

load_dotenv()
from core import alerts, db
from core.detector import Monitor

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
monitor = Monitor()

def hash_pw(password):
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()

def setup():
    db.init()
    if not db.run("SELECT 1 FROM users WHERE role='admin'"):
        password = os.getenv("ADMIN_PASSWORD") or secrets.token_urlsafe(9)
        db.run("INSERT INTO users(username,password,role,approved) VALUES('admin',?,'admin',1)",
               (hash_pw(password),))
        if not os.getenv("ADMIN_PASSWORD"):
            print("Admin login -> username: admin  password:", password)

@app.before_request
def load_user():
    rows = db.run("SELECT * FROM users WHERE id=?", (session.get("uid"),))
    g.user = rows[0] if rows else None
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)

def need(admin=False):
    def wrap(view):
        @wraps(view)
        def inner(*args, **kwargs):
            if not g.user:
                return redirect(url_for("login"))
            if not g.user["approved"] or (admin and g.user["role"] != "admin"):
                abort(403)
            return view(*args, **kwargs)
        return inner
    return wrap

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        name = request.form["username"].strip()
        password = request.form["password"]
        rows = db.run("SELECT * FROM users WHERE username=?", (name,))
        if request.form["action"] == "register":
            if rows or len(name) < 3 or len(password) < 8:
                flash("Choose a new username (3+ letters) and a password of 8+ characters.")
            else:
                try:
                    db.run("INSERT INTO users(username,password,role,approved) VALUES(?,?,'user',0)",
                           (name, hash_pw(password)))
                    flash("Request sent. Wait for the admin to approve it.")
                except sqlite3.IntegrityError:
                    flash("That username is taken.")
        elif rows and bcrypt.checkpw(password.encode()[:72], rows[0]["password"].encode()):
            if not rows[0]["approved"]:
                flash("Your account is waiting for admin approval.")
            else:
                session.clear()
                session["uid"] = rows[0]["id"]
                return redirect(url_for("dashboard"))
        else:
            flash("Wrong username or password.")
    return render_template("login.html")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@need()
def dashboard():
    return render_template("dashboard.html")

@app.route("/stats")
@need()
def stats():
    fire = "event LIKE 'Fire %'"
    week = db.run(f"""WITH RECURSIVE d(day, n) AS (
        SELECT date('now','localtime','-6 days'), 1 UNION ALL SELECT date(day,'+1 day'), n+1 FROM d WHERE n<7)
        SELECT day, (SELECT COUNT(*) FROM logs WHERE {fire} AND substr(ts,1,10)=day) AS count FROM d""")
    recent = db.run(f"SELECT id, ts, event, ack FROM logs WHERE {fire} ORDER BY id DESC LIMIT 5")
    totals = db.run(f"SELECT COUNT(*) AS total, COALESCE(SUM(ack=''),0) AS open FROM logs WHERE {fire}")[0]
    return jsonify(week=week, recent=recent, today=week[-1]["count"], **totals)

@app.post("/ack/<int:log_id>")
@need()
def acknowledge(log_id):
    db.run("UPDATE logs SET ack=? WHERE id=? AND ack=''", (g.user["username"], log_id))
    return "", 204

@app.route("/logs.csv")
@need()
def logs_csv():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Time", "Event", "Status", "Acknowledged by"])
    for r in db.run("SELECT * FROM logs ORDER BY id DESC"):
        writer.writerow([r["ts"], r["event"], r["status"], r["ack"]])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=fire_logs.csv"})

@app.route("/video")
@need()
def video():
    def frames():
        while True:
            if monitor.jpeg:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + monitor.jpeg + b"\r\n"
            time.sleep(0.08)
    return Response(frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

@app.route("/status")
@need()
def status():
    return jsonify(monitor.status())

@app.post("/snapshot")
@need()
def snapshot():
    name = monitor.snapshot()
    if name:
        db.add_log("Manual snapshot", "Saved", name)
    flash("Snapshot saved to Logs." if name else "No camera frame yet.")
    return redirect(url_for("dashboard"))

@app.route("/snapshots/<name>")
@need()
def snapshot_file(name):
    return send_from_directory(os.path.abspath("snapshots"), name)

@app.route("/logs")
@need()
def logs():
    where = "WHERE event LIKE 'Fire%'" if request.args.get("alerts") else ""
    return render_template("logs.html", logs=db.run(f"SELECT * FROM logs {where} ORDER BY id DESC LIMIT 200"))

@app.route("/settings", methods=["GET", "POST"])
@need(admin=True)
def settings():
    if request.method == "POST":
        for key in db.DEFAULTS:
            value = request.form.get(key, "").strip()
            if key.endswith("_on"):
                value = "1" if value else "0"
            elif key.endswith("_conf"):
                try:
                    value = str(min(0.95, max(0.05, float(value))))
                except ValueError:
                    continue
            db.run("UPDATE settings SET value=? WHERE key=?", (value, key))
        flash("Settings saved.")
        return redirect(url_for("settings"))
    users = db.run("SELECT * FROM users WHERE role='user'")
    return render_template("settings.html", s=db.settings(), users=users)

@app.post("/users/<int:uid>/<action>")
@need(admin=True)
def user_action(uid, action):
    if action == "delete":
        db.run("DELETE FROM users WHERE id=? AND role='user'", (uid,))
    elif action in ("approve", "revoke"):
        db.run("UPDATE users SET approved=? WHERE id=? AND role='user'", (int(action == "approve"), uid))
    return redirect(url_for("settings"))

@app.post("/test-alert")
@need(admin=True)
def test_alert():
    alerts.send("WARNING", "This is a test alert.")
    flash("Test run. See Logs for the result.")
    return redirect(url_for("settings"))

setup()

if __name__ == "__main__":
    monitor.start()
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
