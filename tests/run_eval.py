"""Run all single-customer test cases and score them.
  python tests/run_eval.py --tag mymodel_few_norm [--limit N]
Env knobs (see config.py) select model / prompt / normalisation / mode. Results -> results/<tag>.json.
With LLM_BACKEND=mock the numbers only prove the plumbing works - they are NOT LLM results."""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from servicemate import config, db, logger
from servicemate.agent import ServiceMate
from servicemate.llm import count_tokens, tokenizer_name

SUCCESS = re.compile(r"\b(booked|cancelled|confirmed)\b", re.I)


def check(case, bot, before, after, replies):
    e, res = case["expect"], {}
    nl = bot.trace[min(e.get("turn", 0), len(bot.trace) - 1)]
    nlu = nl["nlu"] or {}
    if "intent" in e:
        res["intent"] = nlu.get("intent") == e["intent"]
    if "slots" in e:
        res["slots"] = all((nlu.get("slots") or {}).get(k) == v for k, v in e["slots"].items())
    if "missing" in e:
        from servicemate import schema
        res["missing"] = set(schema.missing_slots(nlu)) == set(e["missing"]) if nlu else False
    new_active = [k for k, v in after.items() if k not in before and v["status"] == "active"]
    cancelled = [k for k, v in after.items() if k in before and before[k]["status"] == "active" and v["status"] == "cancelled"]
    changed = bool(new_active or cancelled)
    if e.get("no_db_change"):
        res["no_db_change"] = not changed
    if "new_active_bookings" in e:
        res["new_bookings"] = len(new_active) == e["new_active_bookings"]
    if "booking" in e:
        b = e["booking"]
        res["booking"] = any(after[k]["date"] == b["date"] and after[k]["time"] == b["time"] and after[k]["service"] == b["service"]
                             for k in new_active)
    if "cancelled" in e:
        res["cancelled"] = sorted(cancelled) == sorted(e["cancelled"])
    allr = " || ".join(replies).lower()
    if "reply_contains_any" in e:
        res["reply_any"] = any(s.lower() in allr for s in e["reply_contains_any"])
    if "reply_contains_all" in e:
        res["reply_all"] = all(s.lower() in allr for s in e["reply_contains_all"])
    if "reply_not_contains" in e:
        res["reply_not"] = not any(s.lower() in allr for s in e["reply_not_contains"])
    halluc = bool(SUCCESS.search(allr)) and not changed and not any(w in allr for w in ("not ", "can't", "nothing", "no "))
    return res, halluc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="run")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--cases", default=str(Path(__file__).parent / "test_cases.json"))
    a = ap.parse_args()
    cases = json.load(open(a.cases))[: a.limit]
    out, by_cat, by_lang = [], defaultdict(list), defaultdict(list)
    for case in cases:
        db.reset_all()
        bot = ServiceMate(case["customer"], case["session_date"])
        before = db.snapshot()
        logger.log("test_case_start", case=case["id"], category=case["category"], lang=case["lang"])
        replies, usage = [], {"prompt": 0, "completion": 0, "calls": 0, "latency": 0.0}
        for t in case["turns"]:
            replies.append(bot.handle_turn(t))
        for tr in bot.trace:
            for k in usage:
                usage[k] += tr["usage"][k]
        res, halluc = check(case, bot, before, db.snapshot(), replies)
        ok = all(res.values()) and not halluc
        raw = sum(count_tokens(t) for t in case["turns"])
        en = sum(count_tokens(t) for t in case.get("en_equiv", case["turns"]))
        row = {"id": case["id"], "category": case["category"], "lang": case["lang"], "pass": ok, "checks": res,
               "hallucinated_success": halluc, "user_tokens": raw, "user_tokens_en_equiv": en, **usage,
               "nlu_stage": [t.get("nlu_stage") for t in bot.trace], "replies": replies}
        out.append(row)
        by_cat[case["category"]].append(ok)
        by_lang[case["lang"]].append(ok)
        print(f"{'PASS' if ok else 'FAIL'} {case['id']} {case['category']:<14} {res if not ok else ''}")
    summ = {"tag": a.tag, "n": len(out), "pass_rate": sum(r["pass"] for r in out) / len(out),
            "by_category": {k: sum(v) / len(v) for k, v in by_cat.items()},
            "by_language": {k: sum(v) / len(v) for k, v in by_lang.items()},
            "hallucinated_success": sum(r["hallucinated_success"] for r in out),
            "avg_prompt_tokens": sum(r["prompt"] for r in out) / len(out),
            "avg_llm_latency_s": sum(r["latency"] for r in out) / len(out),
            "config": {"backend": config.LLM_BACKEND, "model": config.LLM_MODEL, "prompt": config.SYSTEM_PROMPT_VERSION,
                       "nlu_style": config.NLU_STYLE, "normalize": config.NORMALIZE_HINGLISH, "mode": config.MODE,
                       "history": config.HISTORY_STRATEGY, "tokenizer": tokenizer_name()}}
    print(json.dumps(summ, indent=1))
    Path("results").mkdir(exist_ok=True)
    json.dump({"summary": summ, "cases": out}, open(f"results/{a.tag}.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
