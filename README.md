# ServiceMate: AI Customer-Service Assistant for a Pet Grooming Centre

**Course:** AIMLCZG521, Group Assignment 1
**Group:** 134 | **Variant:** V27 (Pet grooming centre, Special challenge 2: Mixed-language customers)

## Problem statement

PawsPlus Pet Grooming (a synthetic business) receives booking requests from pet owners every day. Many of
them write in English, in Hindi typed in Roman script, or in a mix of both (Hinglish), for example
*"Misty ka nail trim shanivar ko 2 baje book karo"*. Handling these requests by hand is slow, and a careless
automated system can double-book a slot, act on another customer's data, or tell a customer something is booked
when it is not.

This project builds **ServiceMate**, an LLM-based assistant that:

- checks free slots and answers price and opening-hours questions
- books and cancels grooming appointments for the customer's own pets, **only after explicit confirmation**
- understands English, Hinglish and Hindi, and replies in the customer's language
- remembers preferences across visits, **only with the customer's consent**, and forgets them on request
- follows the business rules: closed on Sundays, hourly slots from 09:00 to 17:00, no past dates, a limit on
  bookings per pet, and a late-cancellation fee within 24 hours
- fails honestly: if something goes wrong it says nothing was changed, and it never claims a booking that did not happen

**Special challenge (V27 / challenge 2):** customers mix languages in one message. We handle this with language
detection and a code-level Hinglish-to-English normalisation hint, and we measure its effect on accuracy and token cost.

**Out of scope:** payments, real customer data, voice, and any topic unrelated to grooming bookings.

## Approach in one paragraph

The LLM understands the message and proposes actions, while plain code validates, confirms and executes them.
Simple requests (prices, hours, listing bookings) run as workflows. Booking and cancelling run through our own
ReAct loop (think, act, observe, repeat) with stopping rules. Conversation state, long-term memory, and the
database are kept outside the model, and every LLM call and tool call is written to a JSONL log that our report
numbers come from.

## Repository layout

```
servicemate/      core package (agent, tools, ReAct loop, memory, language handling, DB, logging)
servicemate/prompts/   system and NLU prompts
tests/            unit tests, 33-case evaluation set, returning-customer scenario
scripts/          log summary, cost model, offline experiments
docs/             architecture diagram, design notes, report outline
data/             SQLite DB, memory and state files (generated, not committed)
logs/             JSONL log of every run
results/          evaluation outputs (generated)
```
## Setup
```bash
pip install -r requirements.txt            # optional
cp .env.example .env                       # then export the variables you need
export LLM_BACKEND=openai_compat LLM_MODEL=<model> LLM_BASE_URL=<url> LLM_API_KEY=<key>
```
`LLM_BACKEND=mock` (default) is an offline rules engine that only proves the plumbing. **Never report mock numbers.**

## Run
```bash
python -m servicemate.cli --customer C001 --date 2026-12-01 --reset-db     # interactive chat
python -m servicemate.cli --customer C001 --date 2026-12-02                # a later session = fresh process
```
Customers: C001 Asha (pets Bruno, Misty), C002 Vikram (Coco), C003 Neha (Simba). `--date` is the simulated "today".

## Tests & experiments
```bash
python -m pytest -q tests/test_units.py            # tools, idempotency, ownership, retry/circuit, memory, restart
python tests/run_eval.py --tag <model>_few_norm    # 33 cases (13 Hinglish = 39%) -> results/<tag>.json
python tests/run_scenario.py                       # returning customer: 3 sessions, 3 dates, 3 fresh processes
python scripts/summarize_log.py logs/servicemate_log.jsonl --price-in <usd/1M> --price-out <usd/1M>
python scripts/show_lifecycle.py logs/servicemate_log.jsonl <session_id> <turn>
```
Experiment switches (env): `SM_SYSTEM_PROMPT` v1/v2, `SM_NLU_STYLE` zero/few, `SM_NORMALIZE` 0/1,
`SM_MODE` react/baseline, `SM_HISTORY` window/full/state_only, `SM_BUDGET_POLICY` priority/oldest_first,
`SM_MEMORY_RANK` hybrid/recency, `SM_TOOL_FAIL_RATE` (failure injection), `SM_TEMP_*`.

## Offline experiments (no LLM needed)
```bash
python scripts/exp_language_tokens.py   # Challenge 2 token cost
python scripts/exp_history.py           # 4b short-term memory strategies
python scripts/exp_budget.py            # 4e budget policies
python scripts/exp_memory_rank.py       # 4c retrieval: hybrid vs recency
MODEL_TAG=<model> bash scripts/run_all_experiments.sh   # full matrix with your LLM
python scripts/cost_model.py logs/servicemate_log.jsonl --price-in X --price-out Y --conversations-per-day 200 --turns-per-conv 6
```
Install `tiktoken` before the final runs so token counts are exact. Architecture diagram source: `docs/architecture.mmd`; design notes: `docs/design_notes.md`.

## Layout (names to use in your architecture diagram)
| File | Role |
|---|---|
| `agent.py` `ServiceMate.handle_turn/_route` | conversation manager / router |
| `lang.py` `detect/normalize` | Challenge 2: Hinglish detection + code-level normalisation |
| `schema.py` + `rules.py` | NLU JSON schema, validation, rule-based fallback |
| `react.py` `run_react` | own ReAct loop, stop rules, success-claim guard |
| `baseline.py` | non-adaptive baseline (Task 3c) |
| `tools.py` | tools, business rules, idempotency, retry + circuit breaker |
| `state.py` | conversation state (persisted; survives restart) |
| `memory.py` | long-term memory (consent, upsert, forget, ranked retrieval) |
| `context.py` | short-term memory strategies + token-budget assembly |
| `db.py` | SQLite back-end + synthetic seed |
| `logger.py` / `llm.py` | JSONL log (no prompts, pseudonymised ids) / LLM client |
| `prompts/` | `system_v1/v2`, `nlu_zero/few`, `react` |



## Status

- [x] Project structure and initial scaffold
- [ ] Connect real LLM and run the evaluation matrix
- [ ] Prompt, tool, memory and cost experiments
- [ ] Report, demo video and contribution matrix

## AI assistance disclosure

The initial code scaffold was generated with AI assistance (Claude). The team reviewed, ran and modified it;
details of what was AI-assisted and what the team wrote will be listed in the final report.

## Notes

All data in this repository is synthetic. No real customer information is used.