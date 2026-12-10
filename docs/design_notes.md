# Design notes (raw material for Tasks 1, 2, 4 - edit to match your final results)

## 1a Service description
Users: pet owners of PawsPlus (synthetic). ServiceMate does: (1) check free slots, (2) book/cancel grooming for the
customer's own pets after explicit confirmation, (3) remember preferences/history across visits. Must never: claim a change
that did not happen, touch another customer's data, save preferences without consent, answer off-topic requests.

## 1b Main choices and rejected alternatives
| Choice | Why | Rejected |
|---|---|---|
| LLM proposes, code executes mutations after yes/no | confirmation and idempotency enforced in code, cannot be skipped by a prompt | letting the LLM call book directly (can skip confirm / claim success) |
| Confirmation replies, missing-detail questions, success/failure messages are templated (EN + Hinglish) | success text is generated from the tool result only | free-text LLM success message |
| Customer id injected by code, never by the LLM | ownership by construction + explicit check | trusting an id in model output |
| Memory = consented key/value facts, episodic = bookings table | single source of truth; forget has one place | vector store (overkill for ~10 facts per customer) |
| Hinglish -> English *hint* via code, original kept | cheaper tokens, deterministic dates/times | translating with a second LLM call (cost, latency) |
| Own ReAct loop (no framework) | required by brief; stopping rules visible | LangChain agents |

## 1c Pattern per request
| Request | Pattern | Reason |
|---|---|---|
| "Price of a bath?" / opening hours | workflow (no agent, no tool loop) | fixed lookup |
| "Show my bookings", "What slots are free Dec 3?" | router + single tool call | one deterministic step |
| "Book Bruno's bath, earliest Saturday slot" | agent (ReAct) | check_slots result decides the book args |
| "Book Coco 10am Dec 3" (slot taken) | agent (ReAct) | must observe error and look at alternatives |
| "Cancel BK-0001" | router + confirm (ReAct available) | one dependent validation, then confirm |
| "What do you remember?" / "forget X" | workflow | memory ops are code |

## 2a Prompt v1 -> v2 (measure with SM_SYSTEM_PROMPT)
v1 = 3 lines. v2 adds: scope + services + hours, never-claim-success rule, no-invention rule, other-customer refusal,
Hinglish handling + reply language, date/time formats relative to SESSION_DATE, "leave null, do not guess".
Hypothesis to test: fewer hallucinated slots, fewer wrong refusals; cost: more prompt tokens (see summarize_log).

## 4 Privacy rules
Ask before saving; list exactly what is stored on request; one file per customer; no prompts in logs, ids pseudonymised;
forget = delete fact + scrub state history + no copy in log (verified by tests/run_scenario.py). Booking history is a business record kept in the DB.

## 4e Token budget (default SM_CONTEXT_BUDGET=3500, reserve 400)
Parts in priority order (never cut -> cut first): system prompt, user message, session date/pets, state, memory, history, normalised hint.
`priority` policy shrinks history, then memory, then hint. `oldest_first` is the alternative (drops the head of the block).
Observation from scripts/exp_budget.py: oldest_first removes the session date and pets before the history; priority keeps them.
Limit found: the system prompt + NLU examples alone are ~650 tokens (heuristic count), so budgets below ~1,100 cannot be met by cutting
optional parts - you would have to shorten the prompt (relevant if your team prefers a tight budget).

## Cost model (Task 5c)
monthly = conversations/day x turns/conv x 30 x (mean prompt tokens x price_in + mean completion tokens x price_out). Candidate
optimisations already switchable: yes/no shortcut (0 LLM calls on confirmations), rule pre-check before ReAct, Hinglish normalisation,
history window size, zero- vs few-shot prompt.
