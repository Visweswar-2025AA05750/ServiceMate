"""Task 4c (offline): long-term memory retrieval - hybrid (keyword + intent + recency) vs recency-only.
Metric: precision@k and recall@k of the labelled relevant facts for each query.
  python scripts/exp_memory_rank.py   -> results/memory_rank.json"""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["SM_DATA_DIR"] = tempfile.mkdtemp()
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from servicemate import memory

TODAY = dt.date(2026, 12, 20)
FACTS = [("preferred_time", "morning", "2026-10-01"), ("pet_notes:bruno", "nervous with the dryer", "2026-10-05"),
         ("allergy", "oatmeal shampoo", "2026-11-10"), ("preferred_groomer", "Riya", "2026-11-25"),
         ("pet_notes:misty", "hates nail clippers", "2026-12-10"), ("pet_notes:coco", "needs a muzzle", "2026-12-15"),
         ("language", "hinglish", "2026-12-18")]
QUERIES = [("Bruno bath tomorrow", "book", {"pet_notes:bruno"}), ("Misty nail trim", "book", {"pet_notes:misty"}),
           ("book a slot", "book", {"preferred_time", "preferred_groomer"}),
           ("which shampoo is safe", None, {"allergy"}), ("what time do I like", "check_availability", {"preferred_time"})]
for k, v, d in FACTS:
    memory.upsert("C001", k, v, dt.date.fromisoformat(d))
res = {}
for mode in ("hybrid", "recency"):
    for k in (2, 3):
        P = R = 0.0
        for q, intent, rel in QUERIES:
            got = {f["key"] for f in memory.retrieve("C001", q, intent, k=k, today=TODAY, mode=mode)}
            P += len(got & rel) / k
            R += len(got & rel) / len(rel)
        res[f"{mode}@{k}"] = {"precision": round(P / len(QUERIES), 3), "recall": round(R / len(QUERIES), 3)}
        print(f"{mode}@{k}", res[f"{mode}@{k}"])
(ROOT / "results").mkdir(exist_ok=True)
json.dump(res, open(ROOT / "results/memory_rank.json", "w"), indent=1)
