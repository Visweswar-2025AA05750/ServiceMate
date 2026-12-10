"""Short-term memory strategies + token-budget assembly (Task 4b, 4e)."""
from .llm import count_tokens


def build_history(state, strategy, k):
    h = state.history
    if strategy == "full":
        sel = h
    elif strategy == "window":
        sel = h[-2 * k:]
    elif strategy == "state_only":
        sel = []
    else:
        raise ValueError(strategy)
    return "\n".join(f"{m['role']}: {m['text']}" for m in sel)


def assemble(system, parts, budget, reserve, policy):
    """parts: ordered dict name -> text. user_message is never cut.
    policy 'priority': shrink history -> top-1 memory -> drop history -> drop memory/hints (cheapest value first).
    policy 'oldest_first': drop characters from the oldest part of the block, whatever it is.
    Returns (block, report) where report says what was cut (log it every turn)."""
    parts = dict(parts)
    limit = budget - reserve

    def render(p):
        return "\n".join(f"{k.upper()}:\n{v}" if k == "history" else f"{k.upper()}: {v}"
                         for k, v in p.items() if v != "")
    sys_t = count_tokens(system)
    report = {"budget": budget, "reserve": reserve, "system_tokens": sys_t, "cut": []}
    report["tokens_before"] = sys_t + count_tokens(render(parts))
    if policy == "priority":
        steps = []
        if parts.get("history"):
            lines = parts["history"].split("\n")
            while len(lines) > 2:
                lines = lines[len(lines) // 2:]
                steps.append(("history_halved", "history", "\n".join(lines)))
        steps += [("memory_top1", "memory", parts.get("memory", "").split(";")[0]),
                  ("history_dropped", "history", ""), ("memory_dropped", "memory", ""),
                  ("normalized_hint_dropped", "normalized_hint", "")]
        for name, key, val in steps:
            if sys_t + count_tokens(render(parts)) <= limit:
                break
            if key in parts:
                parts[key] = val
                report["cut"].append(name)
    else:   # oldest_first
        text = render(parts)
        over = sys_t + count_tokens(text) - limit
        if over > 0:
            chars = over * 4
            text = text[chars:]
            report["cut"].append(f"oldest_{chars}_chars")
        report["tokens_after"] = sys_t + count_tokens(text)
        return text, report
    block = render(parts)
    report["tokens_after"] = sys_t + count_tokens(block)
    return block, report
