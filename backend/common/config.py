"""Read config/*.json. Every workstream uses this; nothing is hard-coded (AGENTS.md §2)."""

import json
from functools import cache
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


@cache
def load(name: str) -> dict:
    """load("engine") → contents of config/engine.json."""
    return json.loads((CONFIG_DIR / f"{name}.json").read_text())
