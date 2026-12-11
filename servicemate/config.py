"""Central configuration. Every knob is an environment variable so experiments are reproducible
(record the values you used in your report)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("SM_DATA_DIR", ROOT / "data"))
LOG_PATH = Path(os.getenv("SM_LOG_PATH", ROOT / "logs" / "servicemate_log.jsonl"))
PROMPT_DIR = Path(__file__).parent / "prompts"

# ---- LLM backend: mock | openai_compat | anthropic -------------------------------------------
LLM_BACKEND = os.getenv("LLM_BACKEND", "mock")       # 'mock' is for plumbing tests ONLY
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")  # Ollama/vLLM/OpenAI-compatible
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_TIMEOUT_S = float(os.getenv("LLM_TIMEOUT_S", "60"))

# ---- Prompting / generation -------------------------------------------------------------------
SYSTEM_PROMPT_VERSION = os.getenv("SM_SYSTEM_PROMPT", "v2")   # v1 | v2   (Task 2a)
NLU_STYLE = os.getenv("SM_NLU_STYLE", "few")                   # zero | few (Task 2b)
TEMP_NLU = float(os.getenv("SM_TEMP_NLU", "0.0"))              # extraction: deterministic
TEMP_REACT = float(os.getenv("SM_TEMP_REACT", "0.0"))          # tool choice: deterministic
TEMP_REPLY = float(os.getenv("SM_TEMP_REPLY", "0.3"))          # free-text replies (Task 2d)

# ---- Challenge 2: mixed language ----------------------------------------------------------------
NORMALIZE_HINGLISH = os.getenv("SM_NORMALIZE", "1") == "1"     # code-level Hinglish -> English hint

# ---- Agent ----------------------------------------------------------------------------------------
MODE = os.getenv("SM_MODE", "react")                           # react | baseline  (Task 3c)
MAX_REACT_STEPS = int(os.getenv("SM_MAX_STEPS", "6"))

# ---- Context budget / short-term memory (Task 4b, 4e) -----------------------------------------------
CONTEXT_BUDGET = int(os.getenv("SM_CONTEXT_BUDGET", "3500"))   # total prompt tokens (justify in report)
REPLY_RESERVE = int(os.getenv("SM_REPLY_RESERVE", "400"))
HISTORY_STRATEGY = os.getenv("SM_HISTORY", "window")           # window | full | state_only
HISTORY_WINDOW_TURNS = int(os.getenv("SM_WINDOW", "3"))
BUDGET_POLICY = os.getenv("SM_BUDGET_POLICY", "priority")      # priority | oldest_first
MEMORY_TOP_K = int(os.getenv("SM_MEMORY_K", "3"))
MEMORY_RANK = os.getenv("SM_MEMORY_RANK", "hybrid")            # hybrid | recency

# ---- Tools --------------------------------------------------------------------------------------------
TOOL_FAIL_RATE = float(os.getenv("SM_TOOL_FAIL_RATE", "0"))    # failure injection for Task 3d
TOOL_SEED = int(os.getenv("SM_TOOL_SEED", "7"))
RETRY_WAIT_S = float(os.getenv("SM_RETRY_WAIT", "0.2"))

# ---- Logging ----------------------------------------------------------------------------------------------
LOG_TEXT = os.getenv("SM_LOG_TEXT", "0") == "1"   # raw (name/phone-redacted) text; keep 0 for real users
