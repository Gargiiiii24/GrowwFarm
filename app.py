"""Groww Farm local Flask application. Times are Indian Standard Time."""
import os
import secrets
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask, g, request, session
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
folder = Path(os.getenv("GROWW_DATA", app.instance_path))
folder.mkdir(parents=True, exist_ok=True)
key_file = folder / "secret"
if not key_file.exists():
    key_file.write_bytes(secrets.token_bytes(32))
app.config.update(SECRET_KEY=key_file.read_bytes(), SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=16384)
IST = timezone(timedelta(hours=5, minutes=30))
catalog = {
    "equipment": dict(title="Rent equipment", unit="hour",
                      rates={"Tractor": 800, "Rotary tiller": 600, "Harvester": 2000}),
    "workers": dict(title="Hire workers", unit="hour",
                    rates={"Field crew": 100, "Harvest crew": 120, "Planting crew": 110}),
    "services": dict(title="Farm services", unit="acre",
                     rates={"Ploughing": 1300, "Sowing": 900, "Harvesting": 1800})
}


def database():
    if "db" not in g:
        g.db = sqlite3.connect(folder / "farm.sqlite", timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close_database(error):
    if "db" in g:
        g.db.close()


SCHEMA = """
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL, village TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, admin INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS jobs(
        id INTEGER PRIMARY KEY, owner INTEGER REFERENCES users(id),
        category TEXT, name TEXT, village TEXT, start TEXT, quantity REAL,
        crew INTEGER, rate INTEGER, cost INTEGER, status TEXT DEFAULT 'Confirmed',
        done REAL, source INTEGER REFERENCES jobs(id)
    );
    CREATE UNIQUE INDEX IF NOT EXISTS one_continuation ON jobs(source)
        WHERE status != 'Cancelled';
    """
with app.app_context():
    database().executescript(SCHEMA)


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/health")
def health():
    database().execute("SELECT 1 FROM users LIMIT 1")
    return {"status": "UP"}


@app.before_request
def prepare():
    if not request.path.startswith("/api/"):
        return
    if request.method == "POST":
        payload = request.get_json(silent=True)
        if not request.is_json or not isinstance(payload, dict):
            return {"error": "Expected a JSON object."}, 400
        g.body = payload
    g.user = database().execute("SELECT id,name,village,admin FROM users WHERE id=?",
                                (session.get("id"),)).fetchone()
    if not g.user and request.endpoint not in ("state", "login", "register", "logout"):
        return {"error": "Please sign in again."}, 401


def field(key, limit=60):
    value = g.body.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Check the " + key + " field.")
    return value.strip()


def amount(key, maximum):
    value = g.body.get(key)
    if type(value) not in (int, float) or not 0 < value <= maximum or value * 2 % 1:
        raise ValueError("Use positive half or whole units for " + key + ".")
    return value


@app.errorhandler(ValueError)
def invalid(error):
    return {"error": str(error)}, 400


@app.get("/api/state")
def state():
    result = dict(catalog=catalog, user=None, jobs=[])
    if g.user:
        result["user"] = dict(g.user)
        rows = database().execute("""
            SELECT j.*, u.name AS farmer,
                (SELECT id FROM jobs WHERE source=j.id AND status!='Cancelled') AS followUp
            FROM jobs j JOIN users u ON u.id=j.owner
            WHERE j.owner=? OR ?=1 ORDER BY j.id
        """, (g.user["id"], g.user["admin"]))
        result["jobs"] = [dict(row) for row in rows]
    return result


@app.post("/api/register")
def register():
    email = field("email", 254).lower()
    password = field("password", 128)
    if len(password) < 8 or "@" not in email:
        raise ValueError("Use an email and at least 8 password characters.")
    values = (field("name", 40), field("village"), email, generate_password_hash(password))
    try:
        with database() as db:
            user_id = db.execute("INSERT INTO users(name,village,email,password) VALUES(?,?,?,?)",
                                 values).lastrowid
    except sqlite3.IntegrityError:
        return {"error": "Email already registered. Please sign in."}, 409
    session.clear()
    session["id"] = user_id
    return {"id": user_id}, 201


@app.post("/api/login")
def login():
    user = database().execute("SELECT * FROM users WHERE email=?",
                              (field("email", 254).lower(),)).fetchone()
    if not user or not check_password_hash(user["password"], field("password", 128)):
        return {"error": "Check your email and password."}, 401
    session.clear()
    session["id"] = user["id"]
    return {"id": user["id"]}


@app.post("/api/logout")
def logout():
    session.clear()
    return {"ok": True}


@app.post("/api/jobs")
def create_job():
    category, name, village = field("category"), field("name"), field("village")
    rate = catalog.get(category, {}).get("rates", {}).get(name)
    if not rate:
        raise ValueError("Choose a listed service.")
    start = field("start")
    try:
        stamp = datetime.strptime(start, "%Y-%m-%dT%H:%M").replace(tzinfo=IST)
    except ValueError:
        raise ValueError("Choose a valid date and time.")
    if stamp <= datetime.now(IST):
        raise ValueError("Choose a future time in India.")
    quantity = amount("quantity", 500 if category == "services" else 24)
    crew = g.body.get("crew") if category == "workers" else 1
    if type(crew) is not int or not 1 <= crew <= 100:
        raise ValueError("Choose 1 to 100 workers.")
    source = g.body.get("source")
    owner = g.user["id"]
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if source is not None:
            if type(source) is not int or not 1 <= source < 2**63:
                raise ValueError("Invalid original booking.")
            old = db.execute("SELECT * FROM jobs WHERE id=? AND owner=?", (source, owner)).fetchone()
            if (not old or old["status"] != "Interrupted" or old["name"] != name
                    or old["village"] != village or old["quantity"] - old["done"] != quantity):
                raise ValueError("Check the remaining work.")
            if db.execute("SELECT 1 FROM jobs WHERE source=? AND status!='Cancelled'", (source,)).fetchone():
                return {"error": "Remaining work already booked."}, 409
        if db.execute("""SELECT 1 FROM jobs WHERE owner=? AND name=? AND start=?
                         AND village=? AND status='Confirmed'""", (owner, name, start, village)).fetchone():
            return {"error": "This job is already booked at this time."}, 409
        total = int(rate * quantity * crew)
        identifier = db.execute("""INSERT INTO jobs
            (owner,category,name,village,start,quantity,crew,rate,cost,source)
            VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (owner, category, name, village, start, quantity, crew, rate, total, source)).lastrowid
    return {"id": identifier, "cost": total}, 201


@app.post("/api/jobs/<int:job_id>")
def update_job(job_id):
    status = field("status")
    if status not in ("Cancelled", "Interrupted", "Completed"):
        raise ValueError("Invalid booking status.")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row or (row["owner"] != g.user["id"] and not g.user["admin"]):
            return {"error": "Booking unavailable."}, 404
        if status == "Completed" and not g.user["admin"]:
            return {"error": "Admin access required."}, 403
        if row["status"] != "Confirmed":
            return {"error": "Booking already changed. Refresh the page."}, 409
        done, cost = None, row["cost"]
        if status == "Interrupted":
            done = amount("done", row["quantity"])
            if row["category"] != "services" or done >= row["quantity"]:
                raise ValueError("Enter the completed portion in acres.")
            cost = int(row["rate"] * done)
        db.execute("UPDATE jobs SET status=?,done=?,cost=? WHERE id=?", (status, done, cost, job_id))
    return {"status": status}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "admin":
        with app.app_context(), database() as db:
            changed = db.execute("UPDATE users SET admin=1 WHERE email=?", (sys.argv[2].lower(),))
            print("Admin enabled. Refresh the site." if changed.rowcount else "Register this email first.")
    else:
        app.run(host="127.0.0.1", port=5000)
