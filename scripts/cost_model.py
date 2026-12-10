"""Task 5c: monthly cost from MEASURED tokens (read from the log) and your stated assumptions.
  python scripts/cost_model.py logs/servicemate_log.jsonl --price-in 0.15 --price-out 0.60 --conversations-per-day 200 --turns-per-conv 6
Run it on the log of the baseline config and the optimised config, then compare."""
import argparse
import json

ap = argparse.ArgumentParser()
ap.add_argument("log"); ap.add_argument("--price-in", type=float, required=True); ap.add_argument("--price-out", type=float, required=True)
ap.add_argument("--conversations-per-day", type=float, required=True); ap.add_argument("--turns-per-conv", type=float, required=True)
ap.add_argument("--days", type=int, default=30)
a = ap.parse_args()
p = c = turns = 0
for line in open(a.log, encoding="utf-8"):
    r = json.loads(line)
    if r["kind"] == "turn_end":
        turns += 1; p += r["prompt_tokens"]; c += r["completion_tokens"]
if not turns:
    raise SystemExit("no turn_end records in log")
per_turn = (p / turns / 1e6) * a.price_in + (c / turns / 1e6) * a.price_out
total_turns = a.conversations_per_day * a.turns_per_conv * a.days
print(f"measured over {turns} turns: {p/turns:.0f} prompt + {c/turns:.0f} completion tokens/turn")
print(f"cost/turn=${per_turn:.6f}  monthly turns={total_turns:.0f}  MONTHLY COST=${per_turn*total_turns:.2f}")
