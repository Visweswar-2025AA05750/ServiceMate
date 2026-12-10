"""Aggregate the JSONL log -> tokens, latency, cost per purpose/model.  Every report number should come from here.
  python scripts/summarize_log.py logs/servicemate_log.jsonl --price-in 0.15 --price-out 0.60   (USD per 1M tokens)"""
import argparse
import json
from collections import defaultdict

ap = argparse.ArgumentParser()
ap.add_argument("log")
ap.add_argument("--price-in", type=float, default=0.0)
ap.add_argument("--price-out", type=float, default=0.0)
a = ap.parse_args()
agg = defaultdict(lambda: {"calls": 0, "p": 0, "c": 0, "lat": []})
turns = []
for line in open(a.log, encoding="utf-8"):
    r = json.loads(line)
    if r["kind"] == "llm_call":
        g = agg[(r["model"], r["purpose"])]
        g["calls"] += 1; g["p"] += r["prompt_tokens"]; g["c"] += r["completion_tokens"]; g["lat"].append(r["latency_s"])
    elif r["kind"] == "turn_end":
        turns.append(r)
print(f"{'model':<24}{'purpose':<12}{'calls':>6}{'prompt_tok':>12}{'compl_tok':>11}{'mean_lat_s':>11}{'p95_lat_s':>10}{'cost_usd':>10}")
tot = 0.0
for (m, p), g in sorted(agg.items()):
    lat = sorted(g["lat"]); p95 = lat[int(0.95 * (len(lat) - 1))]
    cost = g["p"] / 1e6 * a.price_in + g["c"] / 1e6 * a.price_out
    tot += cost
    print(f"{m:<24}{p:<12}{g['calls']:>6}{g['p']:>12}{g['c']:>11}{sum(lat)/len(lat):>11.3f}{p95:>10.3f}{cost:>10.5f}")
if turns:
    n = len(turns)
    print(f"\nturns={n} mean_prompt_tokens/turn={sum(t['prompt_tokens'] for t in turns)/n:.1f} "
          f"mean_turn_latency_s={sum(t['latency_s'] for t in turns)/n:.3f} cost/turn=${tot/n:.6f}")
