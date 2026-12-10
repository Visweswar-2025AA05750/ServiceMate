"""Thin LLM client with three backends. Every call is logged (tokens, latency, model)."""
import json
import time
import urllib.request
from dataclasses import dataclass

from . import config, logger

_enc = None


def count_tokens(text: str) -> int:
    """tiktoken (cl100k_base) if installed, else ~4 chars/token. State which one you used in the report."""
    global _enc
    if _enc is None:
        try:
            import tiktoken
            _enc = tiktoken.get_encoding("cl100k_base")
        except Exception:
            _enc = False
    if _enc:
        return len(_enc.encode(text))
    return max(1, round(len(text) / 4))


def tokenizer_name() -> str:
    count_tokens("x")
    return "tiktoken:cl100k_base" if _enc else "heuristic:chars/4"


@dataclass
class LLMResult:
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    model: str


def _post(url, headers, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=config.LLM_TIMEOUT_S) as r:
        return json.loads(r.read().decode())


class LLM:
    def __init__(self, backend=None, model=None):
        self.backend = backend or config.LLM_BACKEND
        self.model = model or config.LLM_MODEL or ("mock-rules" if self.backend == "mock" else "")

    def chat(self, system, user, temperature=0.0, max_tokens=400, purpose="") -> LLMResult:
        t0 = time.perf_counter()
        if self.backend == "mock":
            from .mock_llm import mock_chat
            text = mock_chat(system, user)
            p, c = count_tokens(system + user), count_tokens(text)
        elif self.backend == "openai_compat":
            h = {"Content-Type": "application/json"}
            if config.LLM_API_KEY:
                h["Authorization"] = f"Bearer {config.LLM_API_KEY}"
            d = _post(config.LLM_BASE_URL.rstrip("/") + "/chat/completions", h, {
                "model": self.model, "temperature": temperature, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
            text = d["choices"][0]["message"]["content"] or ""
            u = d.get("usage") or {}
            p = u.get("prompt_tokens") or count_tokens(system + user)
            c = u.get("completion_tokens") or count_tokens(text)
        elif self.backend == "anthropic":
            d = _post("https://api.anthropic.com/v1/messages",
                      {"Content-Type": "application/json", "x-api-key": config.LLM_API_KEY,
                       "anthropic-version": "2023-06-01"},
                      {"model": self.model, "max_tokens": max_tokens, "temperature": temperature,
                       "system": system, "messages": [{"role": "user", "content": user}]})
            text = "".join(b.get("text", "") for b in d["content"])
            u = d.get("usage", {})
            p, c = u.get("input_tokens", 0), u.get("output_tokens", 0)
        else:
            raise ValueError(f"unknown backend {self.backend}")
        lat = time.perf_counter() - t0
        logger.add_usage(p, c, lat)
        logger.log("llm_call", purpose=purpose, backend=self.backend, model=self.model,
                   temperature=temperature, prompt_tokens=p, completion_tokens=c,
                   latency_s=round(lat, 4), prompt_sha=logger.sha(system + user))
        return LLMResult(text, p, c, lat, self.model)
