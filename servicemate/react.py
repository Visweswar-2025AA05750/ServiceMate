"""Own ReAct loop (think -> act -> observe -> repeat) with stopping rules. No framework."""
import json
import re

from . import config, logger, schema, tools

SUCCESS_WORDS = re.compile(r"\b(booked|cancelled|canceled|confirmed|scheduled|done)\b", re.I)


def tool_text():
    return "\n".join(f"- {n}({json.dumps(s['args'])}): {s['desc']}" for n, s in tools.TOOL_SPECS.items())


def _compact(res):
    s = json.dumps(res, ensure_ascii=False)
    return res if len(s) < 700 else {"ok": res.get("ok"), "truncated": s[:600]}


def run_react(llm, system, ctx, nlu, header, step_cb=None):
    """Returns {'status': 'pending'|'final'|'failed', 'pending':..., 'text':..., 'steps': [...]}.
    Stopping rules: max steps; identical repeated call is blocked; 3 consecutive tool failures (circuit breaker
    in tools.safe_call); two unparsable model outputs in a row; any mutating call ends the loop (needs confirmation)."""
    scratch, seen, bad = [], set(), 0
    for step in range(1, config.MAX_REACT_STEPS + 1):
        user = (f"{header}\nINTENT: {nlu['intent']}\nSLOTS: {json.dumps(nlu['slots'])}\n"
                f"SCRATCHPAD: {json.dumps(scratch, ensure_ascii=False)}")
        res = llm.chat(system, user, temperature=config.TEMP_REACT, max_tokens=250, purpose="react_step")
        obj = schema.parse_json(res.text)
        if not isinstance(obj, dict) or not ("action" in obj or "final" in obj):
            bad += 1
            logger.log("react_step", step=step, error="unparsable")
            if bad >= 2:
                return {"status": "failed", "text": None, "steps": scratch}
            scratch.append({"thought": "(invalid output)", "action": {"tool": "none", "args": {}},
                            "observation": {"ok": False, "error": "Reply with ONE valid JSON object."}})
            continue
        bad = 0
        thought = str(obj.get("thought", ""))[:200]
        if "final" in obj:
            logger.log("react_step", step=step, thought=thought, final=True)
            return {"status": "final", "text": str(obj["final"]), "steps": scratch}
        act = obj["action"] if isinstance(obj["action"], dict) else {}
        name, args = act.get("tool"), act.get("args") or {}
        logger.log("react_step", step=step, thought=thought, tool=name)
        sig = json.dumps([name, args], sort_keys=True)
        if sig in seen:
            obs = {"ok": False, "error": "Duplicate call blocked. Use a different action or give a final answer."}
        elif name not in tools.TOOL_SPECS:
            obs = {"ok": False, "error": f"Unknown tool {name}."}
        elif name in tools.MUTATING:
            try:
                tools.validate_mutation(ctx, name, args)
            except tools.ToolError as e:
                obs = {"ok": False, "error": {"code": e.code, "message": e.message, "details": e.details}}
            else:
                scratch.append({"thought": thought, "action": act, "observation": {"ok": True, "pending": True}})
                return {"status": "pending", "pending": {"tool": name, "args": args}, "steps": scratch}
        else:
            obs = tools.safe_call(ctx, name, args)
            if not obs["ok"] and obs["error"].get("code") in ("backend_unavailable", "circuit_open"):
                scratch.append({"thought": thought, "action": act, "observation": _compact(obs)})
                return {"status": "failed", "text": None, "steps": scratch, "backend_down": True}
        seen.add(sig)
        scratch.append({"thought": thought, "action": {"tool": name, "args": args}, "observation": _compact(obs)})
    return {"status": "failed", "text": None, "steps": scratch}


def guard_final(text, executed_change):
    """Never let free text claim success that did not happen."""
    if text and not executed_change and SUCCESS_WORDS.search(text):
        return None
    return text
