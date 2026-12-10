"""Run:  python -m servicemate.cli --customer C001 --date 2026-12-01 [--turns-file t.json] [--reset-db]"""
import argparse
import json

from . import db
from .agent import ServiceMate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--customer", required=True)
    ap.add_argument("--date", required=True, help="session date YYYY-MM-DD (simulated 'today')")
    ap.add_argument("--turns-file", help="JSON list of user messages (non-interactive)")
    ap.add_argument("--reset-db", action="store_true", help="re-seed synthetic DB and wipe memory/state")
    ap.add_argument("--mode", choices=["react", "baseline"])
    a = ap.parse_args()
    if a.reset_db:
        db.reset_all()
    elif not db.db_path().exists():
        db.reset_db()
    bot = ServiceMate(a.customer, a.date, mode=a.mode)
    if bot.notice:
        print("Bot:", bot.notice)
    if a.turns_file:
        for t in json.load(open(a.turns_file)):
            print("You:", t)
            print("Bot:", bot.handle_turn(t))
        return
    print("ServiceMate (type 'quit' to exit)")
    while True:
        try:
            t = input("You: ").strip()
        except EOFError:
            break
        if t.lower() in ("quit", "exit"):
            break
        if t:
            print("Bot:", bot.handle_turn(t))


if __name__ == "__main__":
    main()
