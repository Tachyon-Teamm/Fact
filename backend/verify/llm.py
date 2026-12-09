"""The one place C talks to an LLM (Claude Haiku on Amazon Bedrock).

- Output is constrained JSON (structured outputs, `output_config.format`), then validated again in code.
- Invalid output, a timeout or an API error → one retry, then LLMError (Review Focus 3). Callers turn that into
  CANNOT_VERIFY with reason ERROR; nothing here ever writes user-facing text (D-020).
- Claude Haiku 5.5 rejects non-default sampling parameters, so determinism comes from the schema, a fixed prompt
  and low effort, not from `temperature=0`.
- Tests inject a fake client with the same `messages.create(...)` shape.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, Protocol

from backend.common.config import load

log = logging.getLogger(__name__)

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"
PROMPT_NAMES = ("claim_extract", "stance")
DEFAULT_MODEL = "anthropic.claude-haiku-5-5"  # Bedrock ID; config/models.json "llm" (A's file) overrides it


class LLMError(RuntimeError):
    """The LLM step failed after its retry. The claim becomes CANNOT_VERIFY with reason ERROR."""


@dataclass
class CostMeter:
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, usage: Any) -> None:
        with self._lock:
            self.llm_calls += 1
            self.input_tokens += int(getattr(usage, "input_tokens", 0) or 0)
            self.output_tokens += int(getattr(usage, "output_tokens", 0) or 0)

    def as_dict(self) -> dict:
        p = load("engine").get("price_per_mtok_usd", {"input": 0.10, "output": 0.50})
        usd = (self.input_tokens * p["input"] + self.output_tokens * p["output"]) / 1e6
        # model + prompt hashes make every result reproducible: which model and which prompt text produced it
        return {"llm_calls": self.llm_calls, "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "est_usd": round(usd, 5), "model": model_id(),
                "prompts": {n: prompt_version(n) for n in PROMPT_NAMES}}


class MessagesClient(Protocol):
    messages: Any  # .create(model=..., max_tokens=..., system=..., messages=..., output_config=...)


def model_id() -> str:
    env = os.environ.get("FC_LLM_MODEL")
    if env:
        return env
    configured = load("models").get("llm", "")
    return configured if configured and configured != "SET_ME" else DEFAULT_MODEL


@cache
def _default_client() -> MessagesClient:
    from anthropic import AnthropicBedrockMantle  # pyright: ignore[reportPrivateImportUsage] — documented import

    # SDK retries off: call_json does exactly one retry itself, so the worst case is 2 calls, not 4.
    return AnthropicBedrockMantle(aws_region=load("models").get("region", "us-east-1"), timeout=20.0,
                                  max_retries=0)


@cache
def prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text()


@cache
def prompt_version(name: str) -> str:
    return hashlib.sha256(prompt(name).encode()).hexdigest()[:8]


def call_json(system: str, user: str, schema: dict, *, client: MessagesClient | None = None,
              meter: CostMeter | None = None, max_tokens: int = 4000) -> dict:
    """One structured-output call. Returns the parsed JSON object, or raises LLMError after one retry."""
    client = client or _default_client()
    last: Exception | None = None
    for attempt in range(2):
        try:
            resp = client.messages.create(
                model=model_id(),
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            )
            if meter is not None:
                meter.add(getattr(resp, "usage", None))
            if getattr(resp, "stop_reason", None) in ("refusal", "max_tokens"):
                raise LLMError(f"stop_reason={resp.stop_reason}")
            text = next(b.text for b in resp.content if getattr(b, "type", None) == "text")
            data = json.loads(text)
            if not isinstance(data, dict):
                raise LLMError("not a JSON object")
            return data
        except Exception as e:  # noqa: BLE001 — any failure (bad JSON, timeout, API error) gets one retry
            last = e
            log.warning("llm call failed (attempt %d): %s", attempt + 1, type(e).__name__)
    raise LLMError(f"LLM call failed after retry: {last!r}") from last
