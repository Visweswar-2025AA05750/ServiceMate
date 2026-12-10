"""Append-only JSONL log of every LLM call, tool call and turn. Never edit the file by hand.
Privacy: customer ids are pseudonymised, prompts are NOT logged (only token counts + hash),
and user text is logged only when SM_LOG_TEXT=1 (use that for synthetic test data only)."""
import datetime
import hashlib
import json
import re
import threading

from . import config

_lock = threading.Lock()
_ctx = {"session": None, "customer": None, "turn": 0, "names": []}
_usage = {"prompt": 0, "completion": 0, "calls": 0, "latency": 0.0}
PHONE = re.compile(r"\+?\d[\d\s-]{8,}\d")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def set_context(**kw):
    _ctx.update(kw)


def pseudo(cid):
    return "c_" + hashlib.sha256(str(cid).encode()).hexdigest()[:8] if cid else None


def redact(text):
    t = str(text)
    for n in sorted(_ctx["names"], key=len, reverse=True):
        if n:
            t = re.sub(re.escape(n), "<NAME>", t, flags=re.I)
    return EMAIL.sub("<EMAIL>", PHONE.sub("<PHONE>", t))


def sha(text):
    return hashlib.sha256(str(text).encode()).hexdigest()[:10]


def reset_usage():
    _usage.update(prompt=0, completion=0, calls=0, latency=0.0)


def get_usage():
    return dict(_usage)


def add_usage(p, c, lat):
    _usage["prompt"] += p
    _usage["completion"] += c
    _usage["calls"] += 1
    _usage["latency"] += lat


def log(kind, **fields):
    rec = {"ts": datetime.datetime.now().isoformat(timespec="milliseconds"), "kind": kind,
           "session": _ctx["session"], "customer": pseudo(_ctx["customer"]), "turn": _ctx["turn"]}
    rec.update(fields)
    config.LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock, open(config.LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
