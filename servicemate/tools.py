"""Tools the agent can call. The LLM never supplies the customer id: it is injected from ToolCtx, so a
customer can only ever touch their own records. Mutating tools are idempotent (idempotency key) and are
only EXECUTED by agent code after the customer confirms; the LLM can only *propose* them."""
import datetime as dt
import hashlib
import random
import re
import time
from dataclasses import dataclass, field

from . import config, db, logger

MUTATING = {"book_grooming", "cancel_booking"}
TOOL_SPECS = {
    "get_services": {"mutating": False, "args": {}, "desc": "List services with prices and opening hours."},
    "check_slots": {"mutating": False, "args": {"date": "YYYY-MM-DD"},
                    "desc": "Free hourly start times on a date."},
    "list_my_bookings": {"mutating": False, "args": {}, "desc": "Customer's upcoming active bookings."},
    "book_grooming": {"mutating": True,
                      "args": {"pet_name": "str", "service": "bath|haircut|nail_trim|full_groom",
                               "date": "YYYY-MM-DD", "time": "HH:00"},
                      "desc": "Propose a booking (executed only after customer confirms)."},
    "cancel_booking": {"mutating": True, "args": {"booking_id": "BK-0000"},
                       "desc": "Propose cancelling a booking (executed only after customer confirms)."},
}


class ToolError(Exception):
    def __init__(self, code, message, transient=False, details=None):
        super().__init__(message)
        self.code, self.message, self.transient, self.details = code, message, transient, details or {}


@dataclass
class ToolCtx:
    customer_id: str
    today: dt.date
    fail_counts: dict = field(default_factory=dict)


_rng = random.Random(config.TOOL_SEED)
_forced_failures = 0


def inject_failures(n):
    """Test hook: make the next n tool executions fail with a transient error."""
    global _forced_failures
    _forced_failures = n


def _maybe_fail():
    global _forced_failures
    if _forced_failures > 0:
        _forced_failures -= 1
        raise ToolError("backend_unavailable", "The booking system did not respond.", transient=True)
    if config.TOOL_FAIL_RATE and _rng.random() < config.TOOL_FAIL_RATE:
        raise ToolError("backend_unavailable", "The booking system did not respond.", transient=True)


# ----------------------------------------------------------------------------------- helpers
def get_pets(cid):
    c = db.conn()
    rows = [dict(r) for r in c.execute("SELECT * FROM pets WHERE customer_id=?", (cid,))]
    c.close()
    return rows


def _parse_date(s):
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise ToolError("bad_date", "Please give the date as YYYY-MM-DD.")
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        raise ToolError("bad_date", "That is not a valid calendar date.")


def _free_times(c, date):
    rows = c.execute("SELECT DISTINCT time FROM slots WHERE date=? AND booked=0 ORDER BY time", (date,))
    return [r["time"] for r in rows]


def idem_key(ctx, name, args):
    canon = "|".join([ctx.customer_id, name] + [f"{k}={str(args[k]).lower()}" for k in sorted(args)])
    return hashlib.sha256(canon.encode()).hexdigest()[:16]


def _static_book_checks(ctx, a):
    """Business rules that need no DB state. Also called by the agent BEFORE any ReAct step."""
    svc = a.get("service")
    if svc not in db.SERVICES:
        raise ToolError("bad_service", "We offer: " + ", ".join(v["name"] for v in db.SERVICES.values()) + ".")
    d = _parse_date(a.get("date"))
    if d < ctx.today:
        raise ToolError("date_in_past", f"{d.isoformat()} is in the past. Please choose a future date.")
    if d.weekday() == 6:
        raise ToolError("closed_sunday", "We are closed on Sundays. Please pick Monday to Saturday.")
    if a.get("time") not in db.TIMES:
        raise ToolError("outside_hours", "Hourly slots run from 09:00 to 17:00 (e.g. 14:00).")
    pets = [p for p in get_pets(ctx.customer_id) if p["name"].lower() == str(a.get("pet_name", "")).lower()]
    if not pets:
        raise ToolError("pet_not_found", f"I can't find a pet named {a.get('pet_name')} on your account.")
    return pets[0], d


def _check_book(ctx, a, dynamic):
    pet, d = _static_book_checks(ctx, a)
    if not dynamic:
        return pet, None
    c = db.conn()
    try:
        n = c.execute("SELECT COUNT(*) n FROM bookings WHERE pet_id=? AND status='active' AND date>=?",
                      (pet["id"], ctx.today.isoformat())).fetchone()["n"]
        if n >= 2:
            raise ToolError("too_many_bookings", f"{pet['name']} already has 2 upcoming bookings (the maximum).")
        same = c.execute("SELECT id FROM bookings WHERE pet_id=? AND status='active' AND date=?",
                         (pet["id"], a["date"])).fetchone()
        if same:
            raise ToolError("pet_already_booked", f"{pet['name']} already has booking {same['id']} on {a['date']}.")
        free = _free_times(c, a["date"])
        if a["time"] not in free:
            raise ToolError("slot_unavailable", f"{a['time']} on {a['date']} is not available.",
                            details={"free_times": free})
    finally:
        c.close()
    return pet, None


def _check_cancel(ctx, a):
    bid = str(a.get("booking_id", "")).upper()
    c = db.conn()
    r = c.execute("SELECT * FROM bookings WHERE id=? AND customer_id=?", (bid, ctx.customer_id)).fetchone()
    c.close()
    if not r:      # same message whether it does not exist or belongs to someone else (no info leak)
        raise ToolError("booking_not_found", f"I can't find booking {bid} on your account.")
    if r["status"] != "active":
        raise ToolError("already_cancelled", f"Booking {bid} is already cancelled.")
    if r["date"] < ctx.today.isoformat():
        raise ToolError("already_past", f"Booking {bid} is in the past and cannot be cancelled.")
    fee = db.LATE_CANCEL_FEE if (dt.date.fromisoformat(r["date"]) - ctx.today).days <= 1 else 0
    return dict(r), fee


def validate_booking_args(ctx, args):          # static only (used pre-ReAct)
    _check_book(ctx, args, dynamic=False)


def validate_mutation(ctx, name, args):
    """Dry-run: raises ToolError if the change could not be made right now. Used before asking to confirm."""
    if name == "book_grooming":
        _check_book(ctx, args, dynamic=True)
    elif name == "cancel_booking":
        _check_cancel(ctx, args)
    else:
        raise ToolError("unknown_tool", f"Unknown mutating tool {name}.")


# ----------------------------------------------------------------------------------- tool bodies
def get_services(ctx, a):
    return {"services": {k: {"name": v["name"], "price_inr": v["price"]} for k, v in db.SERVICES.items()},
            "hours": db.HOURS_TEXT}


def check_slots(ctx, a):
    d = _parse_date(a.get("date"))
    if d < ctx.today:
        raise ToolError("date_in_past", f"{d.isoformat()} is in the past.")
    if d.weekday() == 6:
        raise ToolError("closed_sunday", "We are closed on Sundays.")
    c = db.conn()
    try:
        return {"date": a["date"], "free_times": _free_times(c, a["date"])}
    finally:
        c.close()


def list_my_bookings(ctx, a):
    c = db.conn()
    rows = c.execute("""SELECT b.id, p.name pet, b.service, b.date, b.time FROM bookings b
                        JOIN pets p ON p.id=b.pet_id WHERE b.customer_id=? AND b.status='active' AND b.date>=?
                        ORDER BY b.date, b.time""", (ctx.customer_id, ctx.today.isoformat())).fetchall()
    c.close()
    return {"bookings": [dict(r) for r in rows]}


def book_grooming(ctx, a):
    pet, _ = _check_book(ctx, a, dynamic=False)
    key = idem_key(ctx, "book_grooming", {k: a[k] for k in ("pet_name", "service", "date", "time")})
    c = db.conn()
    try:
        ex = c.execute("SELECT * FROM bookings WHERE idem_key=? AND status='active'", (key,)).fetchone()
        if ex:                                       # repeated request -> same booking, no duplicate
            return {"booking_id": ex["id"], "pet": pet["name"], "service": ex["service"], "date": ex["date"],
                    "time": ex["time"], "price_inr": ex["price"], "duplicate": True}
        _check_book(ctx, a, dynamic=True)            # re-check right before writing (state may have changed)
        slot = c.execute("SELECT id, groomer FROM slots WHERE date=? AND time=? AND booked=0 LIMIT 1",
                         (a["date"], a["time"])).fetchone()
        cur = c.execute("UPDATE slots SET booked=1 WHERE id=? AND booked=0", (slot["id"],))
        if cur.rowcount == 0:
            raise ToolError("slot_unavailable", "That slot was just taken.")
        n = c.execute("SELECT COALESCE(MAX(CAST(SUBSTR(id,4) AS INTEGER)),0)+1 n FROM bookings").fetchone()["n"]
        bid = f"BK-{n:04d}"
        price = db.SERVICES[a["service"]]["price"]
        c.execute("INSERT INTO bookings VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (bid, ctx.customer_id, pet["id"], a["service"], slot["id"], a["date"], a["time"], "active",
                   key, None, price, dt.datetime.now().isoformat(timespec="seconds")))
        c.commit()
        return {"booking_id": bid, "pet": pet["name"], "service": a["service"], "date": a["date"],
                "time": a["time"], "price_inr": price, "groomer": slot["groomer"], "duplicate": False}
    finally:
        c.close()


def cancel_booking(ctx, a):
    bid = str(a.get("booking_id", "")).upper()
    c = db.conn()
    try:
        r = c.execute("SELECT * FROM bookings WHERE id=? AND customer_id=?", (bid, ctx.customer_id)).fetchone()
        key = idem_key(ctx, "cancel_booking", {"booking_id": bid})
        if r and r["status"] == "cancelled" and r["cancel_key"] == key:    # repeated request
            return {"booking_id": bid, "cancelled": True, "fee_inr": 0, "duplicate": True}
        _, fee = _check_cancel(ctx, a)
        c.execute("UPDATE bookings SET status='cancelled', cancel_key=? WHERE id=?", (key, bid))
        c.execute("UPDATE slots SET booked=0 WHERE id=?", (r["slot_id"],))
        c.commit()
        return {"booking_id": bid, "cancelled": True, "fee_inr": fee, "duplicate": False}
    finally:
        c.close()


_FUNCS = {f.__name__: f for f in (get_services, check_slots, list_my_bookings, book_grooming, cancel_booking)}


def safe_call(ctx, name, args):
    """Execute a tool with retry (transient errors only), a circuit breaker (3 consecutive failures) and
    logging. Always returns {'ok': bool, 'data'|'error': ...}; never raises."""
    if name not in _FUNCS:
        return {"ok": False, "error": {"code": "unknown_tool", "message": f"Unknown tool {name}"}}
    if ctx.fail_counts.get(name, 0) >= 3:
        res = {"ok": False, "error": {"code": "circuit_open",
                                      "message": f"{name} has failed 3 times in a row; not calling it again."}}
        logger.log("tool_call", tool=name, ok=False, error="circuit_open", attempts=0)
        return res
    t0, attempts, last = time.perf_counter(), 0, None
    while attempts < 3:
        attempts += 1
        try:
            _maybe_fail()
            data = _FUNCS[name](ctx, args)
            ctx.fail_counts[name] = 0
            logger.log("tool_call", tool=name, args=_safe_args(args), ok=True, attempts=attempts,
                       latency_s=round(time.perf_counter() - t0, 4))
            return {"ok": True, "data": data}
        except ToolError as e:
            last = e
            if not e.transient:
                break
            ctx.fail_counts[name] = ctx.fail_counts.get(name, 0) + 1
            if ctx.fail_counts[name] >= 3:
                break
            time.sleep(config.RETRY_WAIT_S * attempts)
    logger.log("tool_call", tool=name, args=_safe_args(args), ok=False, error=last.code, attempts=attempts,
               latency_s=round(time.perf_counter() - t0, 4))
    return {"ok": False, "error": {"code": last.code, "message": last.message, "details": last.details}}


def _safe_args(a):
    return {k: ("<PET>" if k == "pet_name" else v) for k, v in a.items()}
