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

## Quick start

```bash
python -m servicemate.cli --customer C001 --date 2026-12-01 --reset-db
```

- `--date` sets the simulated "today". Run later sessions with a later date and without `--reset-db`.
- Demo customers (synthetic): `C001` (pets Bruno, Misty), `C002` (Coco), `C003` (Simba).
- LLM settings are environment variables (`LLM_BACKEND`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY`).
  The default `mock` backend is for offline plumbing tests only.

## Testing

```bash
python -m pytest -q tests/test_units.py
python tests/run_eval.py --tag <run_name>
python tests/run_scenario.py
```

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