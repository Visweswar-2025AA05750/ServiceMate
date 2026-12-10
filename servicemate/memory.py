"""Long-term memory (semantic facts), one file per customer: data/memory/<customer_id>.json.
Episodic memory (past bookings) is NOT duplicated here: it is derived from the bookings table at
retrieval time, so there is a single source of truth and 'forget' has one place to clean.
Design choices (justify/test alternatives in the report):
  * store only small key/value facts the customer explicitly consented to save
  * upsert by key => a changed fact REPLACES the old value (no stale duplicates)
  * retrieval: hybrid score = 2*keyword-overlap + intent-key bonus + recency decay; 'recency' is the alternative
"""
import datetime as dt
import json
import re

from . import config

STOP = {"the", "that", "this", "with", "about", "have", "has", "his", "her", "and", "for", "are", "was",
        "preference", "preferences", "remember", "forget", "please", "pet", "notes", "slots", "slot"}
INTENT_KEYS = {"book": {"preferred_time", "preferred_groomer", "pet_notes", "allergy"},
               "check_availability": {"preferred_time"}, "greeting": {"preferred_time"}}


def _path(cid):
    return config.DATA_DIR / "memory" / f"{cid}.json"


def load(cid):
    p = _path(cid)
    return json.loads(p.read_text()) if p.exists() else {"facts": []}


def _save(cid, d):
    p = _path(cid)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1))


def upsert(cid, key, value, today):
    d = load(cid)
    key = key.lower().strip()
    for f in d["facts"]:
        if f["key"] == key:
            old = f["value"]
            f.update(value=value, updated=str(today))
            _save(cid, d)
            return "updated" if old != value else "unchanged"
    d["facts"].append({"key": key, "value": value, "updated": str(today)})
    _save(cid, d)
    return "added"


def _tokens(s):
    return {w for w in re.findall(r"[a-z]{3,}", s.lower()) if w not in STOP}


def forget(cid, text=None, everything=False):
    """Returns the list of removed keys. Matches a fact if any content word of `text` appears in its key/value."""
    d = load(cid)
    if everything or (text and re.search(r"\b(everything|all)\b", text.lower())):
        removed = [f["key"] for f in d["facts"]]
        d["facts"] = []
    else:
        q = _tokens(text or "")
        removed = [f["key"] for f in d["facts"] if q & _tokens(f["key"] + " " + f["value"])]
        d["facts"] = [f for f in d["facts"] if f["key"] not in removed]
    _save(cid, d)
    return removed


def retrieve(cid, query, intent=None, k=None, today=None, mode=None):
    k, mode = k or config.MEMORY_TOP_K, mode or config.MEMORY_RANK
    facts = load(cid)["facts"]
    today = today or dt.date.today()
    q = _tokens(query or "")

    def score(f):
        age = max(0, (today - dt.date.fromisoformat(f["updated"])).days)
        if mode == "recency":
            return -age
        rel = 2 * len(q & _tokens(f["key"] + " " + f["value"]))
        bonus = 1.0 if f["key"].split(":")[0] in INTENT_KEYS.get(intent, set()) else 0.0
        return rel + bonus + 1 / (1 + age / 30)
    return sorted(facts, key=score, reverse=True)[:k]


def fact_str(f):
    return f"{f['key']}={f['value']}"
