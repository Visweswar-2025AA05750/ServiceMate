"""Structured output (NLU JSON) definition, validation in code, and recovery helpers."""
import datetime as dt
import json
import re

from . import db, rules

INTENTS = ["book", "cancel", "check_availability", "list_bookings", "faq", "memory_query", "forget",
           "preference", "greeting", "out_of_scope"]
SLOT_KEYS = ["pet_name", "service", "date", "time", "time_preference", "booking_id"]
REQUIRED = {"book": ["pet_name", "service", "date"], "cancel": ["booking_id"], "check_availability": ["date"]}
TIME_PREFS = {"earliest", "morning", "afternoon", "evening"}


def parse_json(text):
    """Tolerant extraction of the first JSON object from model text (strips code fences / chatter)."""
    t = re.sub(r"```(?:json)?", "", text or "").strip()
    s = t.find("{")
    if s < 0:
        return None
    depth = 0
    for i in range(s, len(t)):
        depth += t[i] == "{"
        depth -= t[i] == "}"
        if depth == 0:
            try:
                return json.loads(t[s:i + 1])
            except json.JSONDecodeError:
                return None
    return None


def validate_nlu(obj):
    """Returns (clean_dict, [error_codes]). Format AND domain checks on the model output."""
    errs = []
    if not isinstance(obj, dict):
        return None, ["not_json_object"]
    clean = {"intent": obj.get("intent"), "secondary_intents": obj.get("secondary_intents") or [],
             "faq_topic": obj.get("faq_topic"), "memory_candidates": obj.get("memory_candidates") or [],
             "forget_text": obj.get("forget_text"), "faq_service": obj.get("faq_service"), "language": obj.get("language") or "en"}
    if clean["intent"] not in INTENTS:
        errs.append("bad_intent")
    sl = obj.get("slots") or {}
    if not isinstance(sl, dict):
        errs.append("slots_not_object")
        sl = {}
    s = {k: (sl.get(k) if sl.get(k) not in ("", "null", "None") else None) for k in SLOT_KEYS}
    if s["date"]:
        try:
            dt.date.fromisoformat(str(s["date"]))
        except ValueError:
            errs.append("bad_date_format")
    if s["time"] and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(s["time"])):
        errs.append("bad_time_format")
    if s["service"] and s["service"] not in db.SERVICES:
        errs.append("bad_service")
    if s["time_preference"] and s["time_preference"] not in TIME_PREFS:
        errs.append("bad_time_pref")
    if s["booking_id"] and not re.fullmatch(r"BK-\d{4}", str(s["booking_id"]).upper()):
        errs.append("bad_booking_id")
    elif s["booking_id"]:
        s["booking_id"] = str(s["booking_id"]).upper()
    if clean["faq_service"] not in (None, *db.SERVICES):
        errs.append("bad_faq_service")
    if clean["faq_topic"] not in (None, "price", "hours"):
        errs.append("bad_faq_topic")
    mc = clean["memory_candidates"]
    if not (isinstance(mc, list) and all(isinstance(x, dict) and {"key", "value"} <= set(x) for x in mc)):
        errs.append("bad_memory_candidates")
        clean["memory_candidates"] = []
    clean["slots"] = s
    return clean, errs


def missing_slots(nlu):
    """Authoritative 'what is missing' computed in code, not trusted from the model."""
    s, intent = nlu["slots"], nlu["intent"]
    miss = [k for k in REQUIRED.get(intent, []) if not s.get(k)]
    if intent == "book":
        if not s.get("service") and "service" not in miss:
            miss.append("service")
        if not (s.get("time") or s.get("time_preference")):
            miss.append("time")
    return miss


def fallback_nlu(text, today, pet_names):
    clean, _ = validate_nlu(rules.rule_based_nlu(text, today, pet_names))
    return clean
