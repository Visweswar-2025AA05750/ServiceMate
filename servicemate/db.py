"""SQLite 'back-end' for the grooming centre. ALL DATA IS SYNTHETIC."""
import datetime as dt
import shutil
import sqlite3

from . import config

SERVICES = {
    "bath": {"name": "Bath & Brush", "price": 600, "minutes": 60},
    "haircut": {"name": "Full Haircut", "price": 900, "minutes": 60},
    "nail_trim": {"name": "Nail Trim", "price": 250, "minutes": 60},
    "full_groom": {"name": "Full Groom", "price": 1400, "minutes": 60},
}
HOURS_TEXT = "We are open Monday to Saturday, 09:00-18:00 (last hourly slot starts at 17:00). Closed on Sundays."
LATE_CANCEL_FEE = 200
GROOMERS = ["Riya", "Sam"]
TIMES = [f"{h:02d}:00" for h in range(9, 18)]


def db_path():
    return config.DATA_DIR / "servicemate.db"


def conn():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(db_path())
    c.row_factory = sqlite3.Row
    return c


SCHEMA = """
CREATE TABLE customers(id TEXT PRIMARY KEY, name TEXT, phone TEXT);
CREATE TABLE pets(id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id TEXT, name TEXT, species TEXT, breed TEXT);
CREATE TABLE slots(id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, time TEXT, groomer TEXT, booked INTEGER DEFAULT 0);
CREATE TABLE bookings(id TEXT PRIMARY KEY, customer_id TEXT, pet_id INTEGER, service TEXT, slot_id INTEGER,
  date TEXT, time TEXT, status TEXT, idem_key TEXT, cancel_key TEXT, price INTEGER, created_at TEXT);
CREATE INDEX idx_slots ON slots(date, time, booked);
"""


def reset_db():
    p = db_path()
    if p.exists():
        p.unlink()
    c = conn()
    c.executescript(SCHEMA)
    c.executemany("INSERT INTO customers VALUES(?,?,?)", [
        ("C001", "Asha Rao", "+91-90000-00001"), ("C002", "Vikram Shah", "+91-90000-00002"),
        ("C003", "Neha Iyer", "+91-90000-00003")])
    c.executemany("INSERT INTO pets(customer_id,name,species,breed) VALUES(?,?,?,?)", [
        ("C001", "Bruno", "dog", "Labrador"), ("C001", "Misty", "cat", "Persian"),
        ("C002", "Coco", "dog", "Poodle"), ("C003", "Simba", "cat", "Tabby")])
    d = dt.date(2026, 11, 28)
    while d <= dt.date(2027, 1, 15):
        if d.weekday() != 6:
            for t in TIMES:
                for g in GROOMERS:
                    c.execute("INSERT INTO slots(date,time,groomer) VALUES(?,?,?)", (d.isoformat(), t, g))
        d += dt.timedelta(days=1)
    for date, times in (("2026-12-03", ["10:00", "11:00"]), ("2026-12-05", ["09:00", "10:00", "11:00"])):
        for t in times:                      # fully booked (both groomers) -> forces ReAct to look further
            c.execute("UPDATE slots SET booked=1 WHERE date=? AND time=?", (date, t))
    seed = [("BK-0001", "C001", "Bruno", "bath", "2026-12-04", "11:00"),
            ("BK-0002", "C002", "Coco", "haircut", "2026-12-02", "10:00"),
            ("BK-0003", "C003", "Simba", "nail_trim", "2026-12-08", "15:00")]
    for bid, cid, pet, svc, date, t in seed:
        slot = c.execute("SELECT id FROM slots WHERE date=? AND time=? AND booked=0 LIMIT 1", (date, t)).fetchone()
        pid = c.execute("SELECT id FROM pets WHERE customer_id=? AND name=?", (cid, pet)).fetchone()["id"]
        c.execute("UPDATE slots SET booked=1 WHERE id=?", (slot["id"],))
        c.execute("INSERT INTO bookings VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (bid, cid, pid, svc, slot["id"], date, t, "active", f"seed-{bid}", None,
                   SERVICES[svc]["price"], "2026-11-20T10:00:00"))
    c.commit()
    c.close()


def reset_all():
    """Fresh DB + wipe conversation state and long-term memory (used by tests/eval, never by the CLI)."""
    for sub in ("state", "memory"):
        shutil.rmtree(config.DATA_DIR / sub, ignore_errors=True)
    reset_db()


def get_customer(cid):
    c = conn()
    r = c.execute("SELECT * FROM customers WHERE id=?", (cid,)).fetchone()
    c.close()
    return dict(r) if r else None


def snapshot():
    c = conn()
    rows = {r["id"]: dict(r) for r in c.execute("SELECT * FROM bookings")}
    c.close()
    return rows
