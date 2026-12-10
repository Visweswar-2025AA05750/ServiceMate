"""Challenge 2 (offline, no LLM): token/char cost of Hinglish vs English-equivalent vs normalised text.
  python scripts/exp_language_tokens.py   -> results/lang_tokens.json
Re-run on your final machine with tiktoken installed; the tokenizer used is recorded in the output."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from servicemate import lang
from servicemate.llm import count_tokens, tokenizer_name

cases = [c for c in json.load(open(ROOT / "tests/test_cases.json")) if c["lang"] == "hi-en"]
rows = []
for c in cases:
    for raw, en in zip(c["turns"], c.get("en_equiv", c["turns"])):
        if lang.yes_no(raw):
            continue
        norm = lang.normalize(raw)
        rows.append({"case": c["id"], "raw": raw, "english_equiv": en, "normalized": norm,
                     "tok_raw": count_tokens(raw), "tok_en": count_tokens(en), "tok_norm": count_tokens(norm),
                     "chars_raw": len(raw), "chars_en": len(en)})
n = len(rows)
summ = {"tokenizer": tokenizer_name(), "n_messages": n,
        "mean_tok_raw": sum(r["tok_raw"] for r in rows) / n, "mean_tok_en": sum(r["tok_en"] for r in rows) / n,
        "mean_tok_norm": sum(r["tok_norm"] for r in rows) / n}
summ["hinglish_overhead_vs_english_pct"] = round(100 * (summ["mean_tok_raw"] / summ["mean_tok_en"] - 1), 1)
summ["normalized_vs_raw_pct"] = round(100 * (summ["mean_tok_norm"] / summ["mean_tok_raw"] - 1), 1)
print(json.dumps(summ, indent=1))
for r in rows:
    print(f"{r['case']}: raw={r['tok_raw']} en={r['tok_en']} norm={r['tok_norm']} | {r['normalized']}")
(ROOT / "results").mkdir(exist_ok=True)
json.dump({"summary": summ, "rows": rows}, open(ROOT / "results/lang_tokens.json", "w"), indent=1, ensure_ascii=False)
