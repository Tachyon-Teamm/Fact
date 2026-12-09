import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api import app as app_mod
from backend.api import complaint, handler, jobs, limits, share
from backend.common.models import CheckResult, Job

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "job_done_bill.json"


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    for k in ("STORE", "BUCKET", "AWS_LAMBDA_FUNCTION_NAME", "JOBS_TABLE"):
        monkeypatch.delenv(k, raising=False)
    jobs.reset()
    limits.reset()
    share.reset()
    yield


@pytest.fixture
def client():
    return TestClient(app_mod.app)


def poll(client, job_id, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/jobs/{job_id}").json()
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def done_job() -> Job:
    return Job.model_validate(json.loads(FIXTURE.read_text()))


def test_check_then_poll_done(client):
    r = client.post("/check", json={"text": "hello", "client_id": "c1"})
    assert r.status_code == 200
    j = poll(client, r.json()["job_id"])
    assert j["status"] == "done"
    CheckResult.model_validate(j["result"])
    assert j["steps"]


def test_unknown_job_404(client):
    assert client.get("/jobs/nope").status_code == 404


def test_run_check_raises_gives_friendly_error(client, monkeypatch):
    def boom(req, report):
        raise RuntimeError("secret input text")

    monkeypatch.setattr(jobs, "run_check", boom)
    r = client.post("/check", json={"text": "secret input text", "client_id": "c1"})
    j = poll(client, r.json()["job_id"])
    assert j["status"] == "error"
    assert j["error"] == "Something went wrong while checking this. Please try again."


def test_rate_limit_429(client, monkeypatch):
    monkeypatch.setattr(limits, "max_per_hour", lambda: 2)
    codes = [client.post("/check", json={"text": "x", "client_id": "c"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert "detail" in client.post("/check", json={"text": "x", "client_id": "c"}).json()


def test_share_snapshot_has_no_pharmacy(client, monkeypatch):
    monkeypatch.setenv("PUBLIC_APP_URL", "https://app.example")
    job = done_job()
    assert job.result.bill_meta.pharmacy_name
    jobs.get_store().put(job)
    r = client.post("/share", json={"job_id": job.job_id})
    assert r.status_code == 200
    url = r.json()["share_url"]
    assert url.startswith("https://app.example/s/")
    snap = client.get("/s/" + url.rsplit("/", 1)[1]).json()
    assert snap["result"]["bill_meta"]["pharmacy_name"] is None
    assert snap["result"]["bill_meta"]["city"] == "Pune"
    # original untouched
    assert jobs.get_store().get(job.job_id).result.bill_meta.pharmacy_name


def test_share_requires_done_and_known(client):
    assert client.post("/share", json={"job_id": "zz"}).status_code == 404
    jobs.get_store().put(Job(job_id="q", status="queued"))
    assert client.post("/share", json={"job_id": "q"}).status_code == 409
    assert client.get("/s/unknown").status_code == 404


def test_complaint_draft(client):
    job = done_job()
    jobs.get_store().put(job)
    r = client.post("/complaint", json={"job_id": job.job_id, "line_no": 1})
    assert r.status_code == 200
    body = r.json()
    assert "Paracetamol 650 Tab 15's" in body["draft_md"]
    assert "[SAMPLE] Pharmacy" not in body["draft_md"]
    assert body["portal_url"].startswith("https://")
    assert body["authority"]
    assert client.post("/complaint", json={"job_id": job.job_id, "line_no": 99}).status_code == 404
    assert client.post("/complaint", json={"job_id": "zz", "line_no": 1}).status_code == 404


def test_complaint_409_when_not_done(client):
    jobs.get_store().put(Job(job_id="q", status="running"))
    assert client.post("/complaint", json={"job_id": "q", "line_no": 1}).status_code == 409


def test_complaint_fills_missing_with_dash():
    job = done_job()
    out = complaint.build(job, job.result.charges[0])
    assert "{" not in out["draft_md"]
    assert "—" in out["draft_md"]


def test_upload_rejects_docx_and_oversize(client):
    r = client.post("/uploads", json={"filename": "a.docx", "content_type": "application/msword", "size": 10})
    assert r.status_code == 400
    assert "application/pdf" in r.json()["detail"]
    r = client.post("/uploads", json={"filename": "a.pdf", "content_type": "application/pdf",
                                      "size": 21 * 1024 * 1024})
    assert r.status_code == 400
    assert "20" in r.json()["detail"]


def test_upload_local_fake(client):
    r = client.post("/uploads", json={"filename": "../my bill!.pdf", "content_type": "application/pdf", "size": 100})
    assert r.status_code == 200
    b = r.json()
    assert b["url"] == "local"
    assert b["upload_key"].startswith("uploads/")
    assert ".." not in b["upload_key"] and " " not in b["upload_key"]


def test_upload_presigned_with_bucket(client, monkeypatch):
    monkeypatch.setenv("BUCKET", "bkt")
    seen = {}

    class FakeS3:
        def generate_presigned_post(self, Bucket, Key, Fields, Conditions, ExpiresIn):
            seen.update(Bucket=Bucket, Key=Key, Fields=Fields, Conditions=Conditions)
            return {"url": "https://s3/bkt", "fields": {"key": Key}}

    monkeypatch.setattr("backend.api.uploads._s3", lambda: FakeS3())
    r = client.post("/uploads", json={"filename": "a.png", "content_type": "image/png", "size": 100})
    assert r.status_code == 200
    assert ["content-length-range", 1, 20 * 1024 * 1024] in seen["Conditions"]
    assert {"Content-Type": "image/png"} in seen["Conditions"]


def test_handler_routes(monkeypatch):
    called = {}
    monkeypatch.setattr(handler, "run_job", lambda job_id, req: called.update(job=job_id, req=req))
    out = handler.handler({"fc_job": {"job_id": "j1", "req": {"text": "t", "client_id": "c"}}}, None)
    assert called["job"] == "j1" and called["req"].client_id == "c"
    assert out == {"ok": True}

    class FakeMangum:
        def __init__(self, app):
            pass

        def __call__(self, event, context):
            return {"http": True}

    monkeypatch.setattr(handler, "Mangum", FakeMangum)
    assert handler.handler({"requestContext": {}}, None) == {"http": True}


def test_lambda_check_invokes_async(client, monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "fn")
    calls = []

    class FakeLambda:
        def invoke(self, **kw):
            calls.append(kw)

    monkeypatch.setattr(jobs, "_lambda", lambda: FakeLambda())
    r = client.post("/check", json={"text": "x", "client_id": "c"})
    assert r.status_code == 200
    assert calls[0]["InvocationType"] == "Event" and calls[0]["FunctionName"] == "fn"
    assert json.loads(calls[0]["Payload"])["fc_job"]["job_id"] == r.json()["job_id"]
    assert client.get(f"/jobs/{r.json()['job_id']}").json()["status"] == "queued"


def test_client_ip_from_lambda_event(monkeypatch):
    class Req:
        scope = {"aws.event": {"requestContext": {"http": {"sourceIp": "1.2.3.4"}}}}  # noqa: RUF012
        client = None

    assert app_mod.client_ip(Req()) == "1.2.3.4"


def test_video_error_gets_specific_message(monkeypatch):
    from backend.api import jobs
    from backend.common.models import CheckRequest, Job

    def boom(req, report):
        raise ValueError("transcript_unavailable")

    monkeypatch.setattr(jobs, "run_check", boom)
    store = jobs.get_store()
    store.put(Job(job_id="v1", status="queued"))
    jobs.run_job("v1", CheckRequest(url="https://youtu.be/x", client_id="00000000-0000-0000-0000-000000000000"))
    j = store.get("v1")
    assert j.status == "error" and "captions" in j.error
