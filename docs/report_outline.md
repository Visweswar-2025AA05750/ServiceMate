# report.pdf outline (<=10 pages + appendices) - fill from YOUR logs

**Page 1:** title; Group 134 -> V27 (row "134 | V27 | Pet grooming centre | 2. Mixed-language"); the four BITS IDs and the
variant calculation; GitHub link; video link; AI-assistance disclosure.

| Section | Evidence to produce (command) |
|---|---|
| 1 Design (1a-1d) | service description; architecture diagram (use file names in README); pattern table (FAQ/list/availability = workflow, no agent; book/cancel = ReAct); lifecycle: `scripts/show_lifecycle.py` |
| 2 Prompting | v1 vs v2 (`SM_SYSTEM_PROMPT`), zero vs few-shot (`SM_NLU_STYLE`) via `run_eval.py`; metrics: intent acc, slot exact-match, missing-detail F1, JSON-valid rate; report missing_details + multi_ask separately; recovery stage counts from `nlu_result.stage`; temperature runs (`SM_TEMP_*`) |
| 3 Tools/ReAct | tests/test_units.py (idempotency, ownership, confirm); `SM_MODE=baseline` vs `react` on category multi_step (task success, #tool calls, tokens); failure runs with `SM_TOOL_FAIL_RATE=0.2`; restart test (`test_pending_confirmation...`) |
| 4 Memory | history strategies (`SM_HISTORY`), memory rank (`SM_MEMORY_RANK`), `run_scenario.py` output, budget policies (`SM_BUDGET_POLICY`, try `SM_CONTEXT_BUDGET=1200` to force cuts; see `context_budget` log lines) |
| 5 Model/cost | >=2 models, `summarize_log.py`; optimisation candidates already in code: yes/no shortcut (no LLM call), rules-before-agent, normalisation (fewer tokens), prompt trimming; monthly cost = measured tokens/turn x assumed turns/day x 30 |
| 6 Challenge | Hinglish: normalised vs raw (`SM_NORMALIZE=1/0`), token cost of `lang=hi-en` rows vs `user_tokens_en_equiv`, accuracy by language; edge cases: "2 baje" (am/pm heuristic), mixed script. Own improvement: pick one (e.g. rules-before-agent, success-claim guard) and show its effect |
| 7 Report | quality rubric (e.g. correctness, groundedness, tone, language match; 1-5; sample >=30 replies); failure analysis with log lines; appendix screenshots: confirm-before-change, recovery from failure, memory after restart |

**Contribution matrix columns:** BITS ID | part owned | files/functions | commit links | video timestamps.
Suggested split: (1) lang.py/schema/prompts + NLU eval, (2) tools/db/react/baseline + tool tests, (3) memory/state/context + scenario,
(4) logging/eval/cost scripts + report. Each person also reviews another's PR.
