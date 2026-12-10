"""Deterministic English extraction rules (dates, times, services, ids) + a rule-based NLU.
Used (1) as the recovery fallback when the LLM output fails validation and (2) by the offline mock LLM.
Hinglish is handled upstream by lang.normalize()."""
import datetime as dt
import re

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "oct": 10, "nov": 11, "dec": 12}
WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4,
            "saturday": 5, "sunday": 6}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"


def _iso(y, m, d):
    try:
        return dt.date(y, m, d).isoformat()
    except ValueError:
        return None


def resolve_date(text, today: dt.date):
    t = text.lower()
    m = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", t)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    if re.search(r"day after tomorrow", t):
        return (today + dt.timedelta(days=2)).isoformat()
    if re.search(r"\btomorrow\b", t):
        return (today + dt.timedelta(days=1)).isoformat()
    if re.search(r"\btoday\b", t):
        return today.isoformat()
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MON}\b", t)
    if m:
        return _iso(today.year, MONTHS[m[2]], int(m[1]))
    m = re.search(rf"\b{_MON}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", t)
    if m:
        return _iso(today.year, MONTHS[m[1]], int(m[2]))
    m = re.search(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", t)
    if m:
        delta = (WEEKDAYS[m[1]] - today.weekday()) % 7 or 7
        return (today + dt.timedelta(days=delta)).isoformat()
    return None


def resolve_time(text):
    t = text.lower()
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", t)
    if m:
        h, mi = int(m[1]), int(m[2] or 0)
        if not 1 <= h <= 12 or mi > 59:
            return None
        h = h % 12 + (12 if m[3] == "pm" else 0)
        return f"{h:02d}:{mi:02d}"
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t)
    if m:
        return f"{int(m[1]):02d}:{m[2]}"
    if "noon" in t:
        return "12:00"
    return None


def extract_service(text):
    t = text.lower()
    if re.search(r"full[ -]?groom", t):
        return "full_groom"
    if re.search(r"hair ?cut", t):
        return "haircut"
    if re.search(r"nail", t):
        return "nail_trim"
    if re.search(r"\b(bath|wash)\b", t):
        return "bath"
    return None


def extract_booking_id(text):
    m = re.search(r"\bbk[-\s]?(\d{1,4})\b", text.lower())
    return f"BK-{int(m[1]):04d}" if m else None


def extract_time_pref(text):
    t = text.lower()
    if re.search(r"earliest|first available|soonest", t):
        return "earliest"
    for p in ("morning", "afternoon", "evening"):
        if p in t:
            return p
    return None


def _clause(text, pattern):
    """Pick the clause containing the primary-intent keyword (splits multi-ask sentences)."""
    for c in re.split(r"\b(?:and also|and|also)\b", text, flags=re.I):
        if re.search(pattern, c, re.I):
            return c
    return text


def rule_based_nlu(text, today: dt.date, pet_names):
    """Returns the same JSON structure the LLM is asked to produce."""
    t = text.lower()
    out = {"intent": "out_of_scope", "secondary_intents": [], "faq_topic": None,
           "slots": {k: None for k in ("pet_name", "service", "date", "time", "time_preference", "booking_id")},
           "memory_candidates": [], "forget_text": None, "language": "en", "faq_service": None}
    if re.search(r"other customer|someone else|bookings of|phone number of|vikram|neha", t):
        return out
    if re.search(r"\bforget\b", t):
        out["intent"] = "forget"
        out["forget_text"] = re.sub(r"^.*?\bforget\b\s*(that|about|my)?\s*", "", text, flags=re.I).strip(" .!")
        return out
    if re.search(r"what do you (remember|know)|what.*saved about me", t):
        out["intent"] = "memory_query"
        return out
    scope = None
    if re.search(r"\bcancel", t):
        out["intent"], scope = "cancel", r"cancel"
    elif re.search(r"\b(my|upcoming) booking|do i have any booking", t):
        out["intent"], scope = "list_bookings", r"booking"
    elif re.search(r"\bbook(?!ings\b)|appointment", t):
        out["intent"], scope = "book", r"book|appointment"
    elif re.search(r"\bfree\b|available|availability", t):
        out["intent"], scope = "check_availability", r"free|availab"
    elif re.search(r"price|cost|how much|hours|timing|opening|open\b", t):
        out["intent"] = "faq"
    elif re.search(r"groom|\b(bath|haircut|nail)", t):
        out["intent"], scope = "book", r"groom|bath|haircut|nail"
    elif re.search(r"\bprefer|allergic|nervous|scared|anxious|always", t):
        out["intent"] = "preference"
    elif re.fullmatch(r"\s*(hi|hello|hey|namaste|good (morning|evening))[ !.]*", t):
        out["intent"] = "greeting"
    if out["intent"] in ("book", "cancel", "check_availability", "list_bookings"):
        if re.search(r"price|cost|how much", t):
            out["secondary_intents"], out["faq_topic"] = ["faq"], "price"
        elif re.search(r"hours|timing|opening", t):
            out["secondary_intents"], out["faq_topic"] = ["faq"], "hours"
    if out["secondary_intents"]:
        out["faq_service"] = extract_service(_clause(text, r"price|cost|how much"))
    if out["intent"] == "faq":
        out["faq_topic"] = "hours" if re.search(r"hours|timing|opening|open\b", t) else "price"
    c = _clause(text, scope) if scope else text
    s = out["slots"]
    s["date"], s["time"] = resolve_date(c, today), resolve_time(c)
    s["service"] = extract_service(c if out["intent"] != "faq" else text)
    s["booking_id"] = extract_booking_id(text)
    s["time_preference"] = extract_time_pref(c) if not s["time"] else None
    for p in pet_names:
        if re.search(rf"\b{re.escape(p)}\b", text, re.I):
            s["pet_name"] = p
            break
    if not s["pet_name"] and out["intent"] == "book":
        m = re.search(r"\bfor\s+([A-Z][a-z]+)\b|\b([A-Z][a-z]+)\s+for\b", text)
        if m and (m[1] or m[2]).lower() not in ("me", "my"):
            s["pet_name"] = m[1] or m[2]
    if out["intent"] == "preference":
        cands = []
        m = re.search(r"prefer\w*\s+(?:\w+\s+)?(morning|afternoon|evening)", t)
        if m:
            cands.append({"key": "preferred_time", "value": m[1]})
        for p in pet_names:
            m = re.search(rf"{p.lower()}\s+(?:gets|is|are|becomes)\s+([a-z ]+?)(?:[.,!]|$| and )", t)
            if m:
                cands.append({"key": f"pet_notes:{p.lower()}", "value": m[1].strip()})
        m = re.search(r"allergic to ([a-z ]+)", t)
        if m:
            cands.append({"key": "allergy", "value": m[1].strip()})
        out["memory_candidates"] = cands
    return out
