"""Task 4e (offline): token-budget policies when space runs short.
Compares 'priority' (shrink history -> memory -> hint, never the user message) with 'oldest_first' truncation.
  python scripts/exp_budget.py   -> results/budget_policies.json"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from servicemate import config, context
from servicemate.llm import count_tokens, tokenizer_name

system = (config.PROMPT_DIR / "system_v2.txt").read_text() + (config.PROMPT_DIR / "nlu_few.txt").read_text()
hist = "\n".join(f"{'user' if i % 2 == 0 else 'assistant'}: earlier message number {i} about slots, prices and bookings for Bruno" for i in range(24))
parts = {"session_date": "2026-12-01", "pets": "Bruno, Misty",
         "memory": "preferred_time=morning; pet_notes:bruno=nervous with the dryer; allergy=oatmeal shampoo",
         "state": '{"intent":"book","slots":{"pet_name":"Bruno"}}', "history": hist,
         "normalized_hint": "Bruno bath tomorrow 3 pm book", "user_message": "Bruno ka bath kal 3 baje book karo"}
out = {"tokenizer": tokenizer_name(), "system_tokens": count_tokens(system), "runs": []}
for budget in (3500, 1500, 1000, 800):
    for policy in ("priority", "oldest_first"):
        block, rep = context.assemble(system, parts, budget, 400, policy)
        keep = {k: (v.split(":")[-1].strip() in block) for k, v in
                {"user_message": parts["user_message"], "pets": "pets: Bruno, Misty", "session_date": "session_date: 2026-12-01"}.items()}
        row = {"budget": budget, "policy": policy, "tokens_before": rep["tokens_before"], "tokens_after": rep["tokens_after"],
               "fits": rep["tokens_after"] <= budget - 400, "cut": rep["cut"],
               "user_message_intact": parts["user_message"] in block, "session_date_intact": "2026-12-01" in block,
               "pets_intact": "Bruno, Misty" in block}
        out["runs"].append(row)
        print(row)
(ROOT / "results").mkdir(exist_ok=True)
json.dump(out, open(ROOT / "results/budget_policies.json", "w"), indent=1)
