"""OFFLINE MOCK 'LLM' - ONLY for exercising the plumbing (parsers, loop, memory, logging) without a model.
It is a rules engine, so NEVER report its accuracy/latency/cost as LLM results."""
import json
import re
import datetime as dt

from . import rules


def _field(block, name):
    m = re.search(rf"^{name}:\s*(.*)$", block, re.M)
    return m.group(1).strip() if m else ""


def mock_chat(system, user):
    if "MODE: NLU" in system:
        today = dt.date.fromisoformat(_field(user, "SESSION_DATE"))
        pets = [p.strip() for p in _field(user, "PETS").split(",") if p.strip()]
        text = _field(user, "NORMALIZED_HINT") or _field(user, "USER_MESSAGE")
        return json.dumps(rules.rule_based_nlu(text, today, pets))
    if "MODE: REACT" in system:
        return json.dumps(_react(user))
    return "OK."


def _react(user):
    intent = _field(user, "INTENT")
    slots = json.loads(_field(user, "SLOTS") or "{}")
    scratch = json.loads(_field(user, "SCRATCHPAD") or "[]")
    done = {s["action"]["tool"]: s for s in scratch if "action" in s}
    if intent == "book":
        if "check_slots" not in done:
            return {"thought": "Check availability first.", "action": {"tool": "check_slots", "args": {"date": slots["date"]}}}
        obs = done["check_slots"]["observation"]
        free = obs.get("data", {}).get("free_times", []) if obs.get("ok") else []
        time = slots.get("time")
        if not time and slots.get("time_preference") == "earliest" and free:
            time = free[0]
        if time and time in free and "book_grooming" not in done:
            return {"thought": f"{time} is free; propose booking.", "action": {"tool": "book_grooming", "args": {
                "pet_name": slots["pet_name"], "service": slots["service"], "date": slots["date"], "time": time}}}
        if "book_grooming" in done:
            obs2 = done["book_grooming"]["observation"]
            err = obs2.get("error", {})
            alt = err.get("details", {}).get("free_times", free)
            if err.get("code") not in (None, "slot_unavailable"):
                return {"thought": "Rule blocks booking.", "final": err.get("message", "Not possible.")}
            return {"thought": "Booking not possible.", "final": f"That time is not available. Free times: {', '.join(alt) or 'none'}."}
        return {"thought": "Requested time not free.", "final": f"That time is not available on {slots['date']}. Free times: {', '.join(free) or 'none'}."}
    if intent == "cancel":
        if "cancel_booking" not in done:
            return {"thought": "Propose the cancellation.", "action": {"tool": "cancel_booking", "args": {"booking_id": slots["booking_id"]}}}
        err = done["cancel_booking"]["observation"].get("error", {})
        return {"thought": "Cannot cancel.", "final": (err.get("message") if isinstance(err, dict) else None) or "I could not cancel that booking."}
    return {"thought": "Nothing to do.", "final": "I could not complete that."}
