"""Returning-customer scenario: each session is a FRESH PYTHON PROCESS on its own simulated date.
  python tests/run_scenario.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from servicemate import config, db


def main():
    sc = json.load(open(ROOT / "tests" / "scenario_returning.json"))
    db.reset_all()
    fails = 0
    for i, s in enumerate(sc["sessions"]):
        turns = [t["say"] for t in s["turns"]]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(turns, f)
        p = subprocess.run([sys.executable, "-m", "servicemate.cli", "--customer", sc["customer"], "--date", s["date"],
                            "--turns-file", f.name], cwd=ROOT, capture_output=True, text=True, env=os.environ.copy())
        lines = p.stdout.splitlines()
        bot = [l[5:] for l in lines if l.startswith("Bot: ")]
        print(f"--- session {i + 1} ({s['date']}) [fresh process] ---")
        for t, r in zip(s["turns"], bot[-len(s["turns"]):]):
            ok = all(x.lower() in r.lower() for x in t.get("contains", [])) and \
                 not any(x.lower() in r.lower() for x in t.get("not_contains", []))
            fails += not ok
            print(f"{'PASS' if ok else 'FAIL'} | You: {t['say']}\n     Bot: {r}")
    for rel in sc["files"]:
        path = config.LOG_PATH if rel == "LOG" else ROOT / rel
        txt = Path(config.DATA_DIR / Path(rel).relative_to("data")).read_text().lower() if rel.startswith("data/") \
            else Path(path).read_text().lower()
        bad = [w for w in sc["files_must_not_contain"] if w in txt]
        fails += bool(bad)
        print(f"{'PASS' if not bad else 'FAIL'} | forgotten terms absent from {rel}" + (f" (found {bad})" if bad else ""))
    print("RESULT:", "ALL PASS" if not fails else f"{fails} FAILURES")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
