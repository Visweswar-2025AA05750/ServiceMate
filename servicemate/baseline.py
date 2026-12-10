"""Task 3c baseline: ONE LLM call (NLU) followed by a fixed, non-adaptive pipeline. No think/observe loop:
it needs an exact time, cannot search for 'earliest', and reports an error instead of looking for alternatives."""
from . import tools


def run_baseline(ctx, nlu):
    s, intent = nlu["slots"], nlu["intent"]
    if intent == "book":
        if not s.get("time"):
            return {"status": "final", "text": "Please tell me the exact time (e.g. 14:00).", "steps": []}
        call = {"tool": "book_grooming", "args": {k: s[k] for k in ("pet_name", "service", "date", "time")}}
    else:
        call = {"tool": "cancel_booking", "args": {"booking_id": s["booking_id"]}}
    try:
        tools.validate_mutation(ctx, call["tool"], call["args"])
    except tools.ToolError as e:
        return {"status": "final", "text": e.message, "steps": []}
    return {"status": "pending", "pending": call, "steps": []}
