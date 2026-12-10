"""Task 4b (offline): compare short-term memory strategies on a scripted first session.
Measures history tokens per turn and which early facts are no longer visible to the model at the end.
  python scripts/exp_history.py   -> results/history_strategies.json
(The mock backend only drives the conversation; nothing here depends on LLM quality.)"""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["SM_DATA_DIR"] = tempfile.mkdtemp()
os.environ["SM_LOG_PATH"] = os.path.join(os.environ["SM_DATA_DIR"], "log.jsonl")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from servicemate import context, db
from servicemate.agent import ServiceMate
from servicemate.llm import count_tokens, tokenizer_name

SESSION = ["Hi", "What is the price of a full groom?", "What are your opening hours?", "What slots are free on December 3?",
           "What slots are free on December 5?", "Misty ko nahlana hai shanivar ko", "2 baje", "haan",
           "List my bookings", "I prefer morning slots", "no", "Cancel booking BK-0001", "yes", "Book Bruno a haircut on Dec 8 at 9am"]
FACTS = {"price 1400 (turn 2)": "1400", "hours (turn 3)": "09:00-18:00", "Dec 3 slots (turn 4)": "2026-12-03",
         "Misty booking (turn 8)": "Misty", "cancel BK-0001 (turn 13)": "BK-0001"}
db.reset_all()
bot = ServiceMate("C001", "2026-12-01")
for t in SESSION:
    bot.handle_turn(t)
hist = bot.state
res = {}
for name, strat, k in [("window_k1", "window", 1), ("window_k2", "window", 2), ("window_k3", "window", 3),
                       ("window_k5", "window", 5), ("full", "full", 0), ("state_only", "state_only", 0)]:
    per_turn = []
    full_hist = hist.history
    for i in range(2, len(full_hist) + 1, 2):                 # state after i/2 turns
        class S: pass
        s = S(); s.history = full_hist[:i]
        per_turn.append(count_tokens(context.build_history(s, strat, k)))
    final = context.build_history(hist, strat, k)
    res[name] = {"mean_history_tokens": round(sum(per_turn) / len(per_turn), 1), "max_history_tokens": max(per_turn),
                 "forgotten_at_end": [f for f, key in FACTS.items() if key not in final]}
print("tokenizer:", tokenizer_name())
for k, v in res.items():
    print(f"{k:<11} mean={v['mean_history_tokens']:>6} max={v['max_history_tokens']:>4} forgotten={v['forgotten_at_end']}")
(ROOT / "results").mkdir(exist_ok=True)
json.dump({"tokenizer": tokenizer_name(), "results": res}, open(ROOT / "results/history_strategies.json", "w"), indent=1)
