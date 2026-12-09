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


GEMINI_DEFAULT_MODEL = "gemini-3.5-flash-lite"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")


def _use_ollama() -> bool:
    return bool(os.environ.get("FC_LOCAL"))


def _use_gemini() -> bool:
    """GEMINI_API_KEY set → Google Gemini API (fallback while Bedrock is locked); otherwise Claude on Bedrock."""
    return bool(os.environ.get("GEMINI_API_KEY"))


def model_id() -> str:
    env = os.environ.get("FC_LLM_MODEL")
    if env:
        return env
    if _use_ollama():
        return os.environ.get("OLLAMA_MODEL", "qwen3.5:2b")
    if _use_gemini():
        return GEMINI_DEFAULT_MODEL
    configured = load("models").get("llm", "")
    return configured if configured and configured != "SET_ME" else DEFAULT_MODEL


class _Obj:
    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)


class GeminiClient:
    """Same `messages.create(...)` shape as the Anthropic client, so call_json and the tests stay unchanged."""

    def __init__(self, api_key: str, http: Any = None, timeout: float = 30.0) -> None:
        import httpx

        self._key = api_key
        self._http = http or httpx.Client(timeout=timeout)
        self.messages = self

    def create(self, *, model: str, max_tokens: int, system: str, messages: list[dict],
               output_config: dict | None = None, **_: Any) -> Any:
        gen: dict = {"maxOutputTokens": max_tokens, "temperature": 0}
        fmt = (output_config or {}).get("format") or {}
        if fmt.get("type") == "json_schema":
            gen["responseMimeType"] = "application/json"
            gen["responseJsonSchema"] = fmt["schema"]
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": m["content"]}]} for m in messages],
                "generationConfig": gen}
        r = self._http.post(GEMINI_URL.format(model=model), json=body, headers={"x-goog-api-key": self._key})
        r.raise_for_status()
        data = r.json()
        cand = (data.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
        finish = cand.get("finishReason")
        stop = {"MAX_TOKENS": "max_tokens", "SAFETY": "refusal", "PROHIBITED_CONTENT": "refusal"}.get(finish,
                                                                                                    "end_turn")
        meta = data.get("usageMetadata") or {}
        return _Obj(content=[_Obj(type="text", text=text)], stop_reason=stop,
                    usage=_Obj(input_tokens=meta.get("promptTokenCount", 0),
                               output_tokens=meta.get("candidatesTokenCount", 0)))


class OllamaClient:
    """Local model via Ollama, same `messages.create(...)` shape. JSON schema goes to Ollama's `format`."""

    def __init__(self, base: str = OLLAMA_URL, http: Any = None) -> None:
        import httpx

        self._base = base.rstrip("/")
        self._http = http or httpx.Client(timeout=180.0)
        self.messages = self

    def create(self, *, model: str, max_tokens: int, system: str, messages: list[dict],
               output_config: dict | None = None, **_: Any) -> Any:
        fmt = ((output_config or {}).get("format") or {}).get("schema")
        body = {"model": model, "stream": False, "think": False,
                "messages": [{"role": "system", "content": system}] + list(messages),
                "options": {"temperature": 0, "num_predict": max_tokens, "num_ctx": 8192}}
        if fmt:
            body["format"] = fmt
        r = self._http.post(f"{self._base}/api/chat", json=body)
        r.raise_for_status()
        data = r.json()
        stop = "max_tokens" if data.get("done_reason") == "length" else "end_turn"
        return _Obj(content=[_Obj(type="text", text=(data.get("message") or {}).get("content", ""))],
                    stop_reason=stop, usage=_Obj(input_tokens=data.get("prompt_eval_count", 0),
                                                 output_tokens=data.get("eval_count", 0)))


@cache
def _default_client() -> MessagesClient:
    if _use_ollama():
        return OllamaClient()
    if _use_gemini():
        return GeminiClient(os.environ["GEMINI_API_KEY"])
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


def _http_detail(e: Exception) -> str:
    """Status + provider error message for HTTP failures (never the request, so never user input)."""
    resp = getattr(e, "response", None)
    if resp is None:
        return ""
    try:
        msg = (resp.json().get("error") or {}).get("message", "")
    except Exception:  # noqa: BLE001
        msg = ""
    return f"status={getattr(resp, 'status_code', '?')} {str(msg)[:200]}"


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
            log.warning("llm call failed (attempt %d): %s %s", attempt + 1, type(e).__name__, _http_detail(e))
    raise LLMError(f"LLM call failed after retry: {last!r}") from last
