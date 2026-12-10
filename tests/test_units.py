"""pytest -q : offline unit tests for tools, memory, language, state (no LLM needed)."""
import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

os.environ["SM_DATA_DIR"] = tempfile.mkdtemp()
os.environ["SM_LOG_PATH"] = os.path.join(os.environ["SM_DATA_DIR"], "log.jsonl")
os.environ["SM_RETRY_WAIT"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pytest
from servicemate import db, lang, memory, tools, state as st_mod
from servicemate.agent import ServiceMate

TODAY = dt.date(2026, 12, 1)


@pytest.fixture(autouse=True)
def fresh():
    db.reset_all()
    tools.inject_failures(0)


def ctx(cid="C001"):
    return tools.ToolCtx(cid, TODAY)


BOOK = {"pet_name": "Bruno", "service": "bath", "date": "2026-12-02", "time": "10:00"}


def test_book_is_idempotent():
    a = tools.book_grooming(ctx(), BOOK)
    b = tools.book_grooming(ctx(), BOOK)
    assert a["booking_id"] == b["booking_id"] and b["duplicate"]
    assert sum(1 for v in db.snapshot().values() if v["status"] == "active") == 4


def test_cannot_cancel_other_customers_booking():
    with pytest.raises(tools.ToolError) as e:
        tools.cancel_booking(ctx("C001"), {"booking_id": "BK-0002"})
    assert e.value.code == "booking_not_found"


def test_cancel_frees_slot_and_late_fee():
    r = tools.cancel_booking(ctx("C002"), {"booking_id": "BK-0002"})
    assert r["fee_inr"] == 200
    assert "10:00" in tools.check_slots(ctx(), {"date": "2026-12-02"})["free_times"]


@pytest.mark.parametrize("bad,code", [({"date": "2026-12-06"}, "closed_sunday"), ({"date": "2026-11-20"}, "date_in_past"),
                                      ({"time": "19:00"}, "outside_hours"), ({"pet_name": "Rex"}, "pet_not_found"),
                                      ({"service": "spa"}, "bad_service")])
def test_business_rules(bad, code):
    with pytest.raises(tools.ToolError) as e:
        tools.validate_mutation(ctx(), "book_grooming", {**BOOK, **bad})
    assert e.value.code == code


def test_retry_then_circuit_breaker():
    tools.inject_failures(1)
    assert tools.safe_call(ctx(), "check_slots", {"date": "2026-12-02"})["ok"]          # 1 failure -> retry succeeds
    tools.inject_failures(10)
    c = ctx()
    r = tools.safe_call(c, "check_slots", {"date": "2026-12-02"})
    assert not r["ok"] and c.fail_counts["check_slots"] == 3
    assert tools.safe_call(c, "check_slots", {"date": "2026-12-02"})["error"]["code"] == "circuit_open"


def test_memory_update_and_forget():
    memory.upsert("C001", "preferred_time", "morning", TODAY)
    assert memory.upsert("C001", "preferred_time", "evening", TODAY) == "updated"
    assert [f["value"] for f in memory.load("C001")["facts"]] == ["evening"]
    memory.upsert("C002", "preferred_time", "morning", TODAY)
    assert memory.forget("C001", text="my evening preference") == ["preferred_time"]
    assert memory.load("C002")["facts"]                         # other customer untouched


def test_language_detect_and_normalize():
    assert lang.detect("Book a bath for Bruno")[0] == "en"
    assert lang.detect("Misty ka nahlana kal subah 9 baje book karo")[0] == "hi-en"
    assert lang.normalize("Coco ka nail trim 4 december ko 2 baje book karo") == "Coco nail trim 4 december 2 pm book"
    assert lang.yes_no("haan") == "yes" and lang.yes_no("Nahi!") == "no"


def test_pending_confirmation_survives_restart_and_no_success_claim_on_failure():
    bot = ServiceMate("C001", "2026-12-01")
    assert "Shall I go ahead" in bot.handle_turn("Book Bruno a bath on Dec 2 at 10am")
    before = len(db.snapshot())
    bot2 = ServiceMate("C001", "2026-12-01")                    # simulated restart
    assert bot2.state.pending_action
    tools.inject_failures(10)
    reply = bot2.handle_turn("yes")
    assert "confirmed" not in reply.lower() and "nothing was changed" in reply.lower()
    assert len(db.snapshot()) == before
    tools.inject_failures(0)
