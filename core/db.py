import sqlite3
from datetime import datetime

DB = "app.db"
DEFAULTS = {"fire_conf": "0.5", "person_conf": "0.45", "email_on": "0", "alert_email": "",
            "sms_on": "0", "alert_phone": ""}

def run(sql, args=()):
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        with con:
            return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()

def init():
    run("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, "
        "password TEXT, role TEXT, approved INTEGER)")
    run("CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY, ts TEXT, event TEXT, "
        "status TEXT, snapshot TEXT)")
    run("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
    if "ack" not in [c["name"] for c in run("PRAGMA table_info(logs)")]:
        run("ALTER TABLE logs ADD COLUMN ack TEXT DEFAULT ''")
    for k, v in DEFAULTS.items():
        run("INSERT OR IGNORE INTO settings VALUES(?,?)", (k, v))

def settings():
    return {r["key"]: r["value"] for r in run("SELECT * FROM settings")}

def add_log(event, status, snapshot=""):
    run("INSERT INTO logs(ts,event,status,snapshot) VALUES(?,?,?,?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), event, status, snapshot))
