"""Test doubles shared by C's tests (no network, no AWS)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

from backend.common.models import Passage

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


class FakeLLM:
    """Same shape as the Anthropic client: `.messages.create(**kw)`. Replies are dicts, raw strings or exceptions."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls: list[dict] = []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw)
        if not self.replies:
            raise AssertionError("FakeLLM: no reply left")
        r = self.replies.pop(0)
        if callable(r) and not isinstance(r, dict):
            r = r(kw)
        if isinstance(r, Exception):
            raise r
        text = r if isinstance(r, str) else json.dumps(r)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=100, output_tokens=20))


def passage(pid="p1", text="No such scheme has been announced by the Government of India.", url=None,
            tier="T1", published=NOW, origin="corpus", score=0.5) -> Passage:
    url = url or f"https://pib.gov.in/{pid}"
    domain = url.split("/")[2]
    return Passage(passage_id=pid, url=url, domain=domain, title=f"T {pid}", publisher="PIB", tier=tier,
                   published_at=published, fetched_at=NOW, text=text, origin=origin, score=score)
