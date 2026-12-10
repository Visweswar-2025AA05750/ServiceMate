#!/usr/bin/env bash
# Full experiment matrix. Set LLM_BACKEND/LLM_MODEL/LLM_BASE_URL/LLM_API_KEY first; run once per model (MODEL_TAG).
# Each run appends to logs/servicemate_log.jsonl (do NOT edit it) and writes results/<tag>.json.
set -e
M=${MODEL_TAG:?set MODEL_TAG, e.g. qwen7b}
export SM_LOG_TEXT=1                                   # synthetic data only
run() { echo "=== $1"; shift; env "$@" python tests/run_eval.py --tag "$TAG"; }
TAG=${M}_sys-v1_zero_norm   run x SM_SYSTEM_PROMPT=v1 SM_NLU_STYLE=zero SM_NORMALIZE=1
TAG=${M}_sys-v2_zero_norm   run x SM_SYSTEM_PROMPT=v2 SM_NLU_STYLE=zero SM_NORMALIZE=1     # prompt v1 -> v2
TAG=${M}_sys-v2_few_norm    run x SM_SYSTEM_PROMPT=v2 SM_NLU_STYLE=few  SM_NORMALIZE=1     # zero vs few-shot
TAG=${M}_sys-v2_few_raw     run x SM_SYSTEM_PROMPT=v2 SM_NLU_STYLE=few  SM_NORMALIZE=0     # Challenge 2 ablation
TAG=${M}_baseline           run x SM_MODE=baseline                                          # Task 3c
TAG=${M}_fail20             run x SM_TOOL_FAIL_RATE=0.2                                     # Task 3d
for T in 0.0 0.3 0.7; do TAG=${M}_tempnlu$T run x SM_TEMP_NLU=$T; done                      # Task 2d
python tests/run_scenario.py                                                                # Task 4c/4d
python scripts/exp_language_tokens.py; python scripts/exp_history.py; python scripts/exp_budget.py; python scripts/exp_memory_rank.py
python scripts/summarize_log.py logs/servicemate_log.jsonl
