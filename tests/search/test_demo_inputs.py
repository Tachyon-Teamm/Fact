"""Demo forwards must be debunked/supported by a page already in the Official Corpus."""
import json
from pathlib import Path

import pytest

from backend.search.api import search_corpus

ROOT = Path(__file__).resolve().parents[2]
FWD = ROOT / "data" / "demo" / "forwards"
MANIFEST = json.loads((FWD / "manifest.json").read_text(encoding="utf-8"))
DOCS = ROOT / "data" / "corpus" / "docs.jsonl"
pytestmark = pytest.mark.skipif(not DOCS.exists(), reason="corpus not built")


def _texts() -> dict[str, str]:
    out = {}
    for line in DOCS.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        out[d["url"]] = d["text"]
    return out


def test_manifest_covers_every_forward_file():
    assert {m["file"] for m in MANIFEST} == {p.name for p in FWD.glob("*.txt")}
    assert sum(m["label"] == "FALSE" for m in MANIFEST) == 5
    assert sum(m["label"] == "TRUE" for m in MANIFEST) == 2


@pytest.mark.parametrize("m", MANIFEST, ids=lambda m: m["file"])
def test_quote_is_verbatim_in_corpus(m):
    assert m["quote"] in _texts()[m["expected_url"]]


@pytest.mark.parametrize("m", MANIFEST, ids=lambda m: m["file"])
def test_forward_ranks_expected_page_first(m):
    text = (FWD / m["file"]).read_text(encoding="utf-8")
    hits = search_corpus(text, 5)
    assert hits and hits[0].url == m["expected_url"]
