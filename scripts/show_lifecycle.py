"""Print understand -> plan -> act -> observe -> respond for one turn, with tokens (Task 1d).
  python scripts/show_lifecycle.py logs/servicemate_log.jsonl <session_id> <turn>"""
import json
import sys

log, sess, turn = sys.argv[1], sys.argv[2], int(sys.argv[3])
for line in open(log, encoding="utf-8"):
    r = json.loads(line)
    if r.get("session") != sess or r.get("turn") != turn:
        continue
    k = r["kind"]
    if k == "llm_call":
        print(f"[LLM:{r['purpose']}] prompt={r['prompt_tokens']} completion={r['completion_tokens']} latency={r['latency_s']}s")
    elif k == "react_step":
        print(f"  [think] step {r.get('step')}: {r.get('thought', '')}")
        if r.get("tool"):
            print(f"  [act]   tool={r['tool']}")
    elif k == "tool_call":
        print(f"  [observe] {r['tool']} ok={r['ok']} attempts={r.get('attempts')} {r.get('error', '')}")
    elif k == "nlu_result":
        print(f"[understand] intent={r['intent']} stage={r['stage']} filled={r['filled']} errors={r['errors']}")
    elif k == "context_budget":
        print(f"[context] {r['tokens_before']} -> {r['tokens_after']} tokens, cut={r['cut']}")
    elif k == "turn_end":
        print(f"[respond] route={r['route']} total prompt={r['prompt_tokens']} completion={r['completion_tokens']} latency={r['latency_s']}s")
