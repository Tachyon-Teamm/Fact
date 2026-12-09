import pytest

from backend.verify import web


@pytest.fixture(autouse=True)
def _offline(tmp_path, monkeypatch):
    """Never touch the network, AWS or the repo's .cache from a test."""
    monkeypatch.setattr(web, "LOCAL_EVIDENCE", tmp_path / ".cache" / "evidence")
    for var in ("BUCKET", "EXA_API_KEY", "GOOGLE_FACTCHECK_API_KEY", "FC_GUARDRAIL_ID", "FC_LLM_MODEL"):
        monkeypatch.delenv(var, raising=False)
