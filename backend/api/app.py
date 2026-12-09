"""FastAPI routes."""

import os

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.api import complaint, jobs, limits, share, uploads
from backend.common.models import CheckRequest, Job

app = FastAPI(title="Fact API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
                   allow_credentials=False)


@app.middleware("http")
async def private_network(request: Request, call_next):
    """Lets a public site (Netlify) call this API on localhost (Chrome Private Network Access preflight)."""
    response = await call_next(request)
    response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


@app.get("/health")
def health() -> dict:
    """Is the API up, and (local mode) is Ollama running with the model pulled?"""
    from backend.verify.llm import model_id

    out: dict = {"ok": True, "local": bool(os.environ.get("FC_LOCAL")), "model": model_id(), "model_ready": None}
    if out["local"]:
        import httpx

        from backend.verify.llm import OLLAMA_URL

        try:
            tags = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=2.0).json().get("models", [])
            out["model_ready"] = any(t.get("name") == out["model"] for t in tags)
        except Exception:  # noqa: BLE001
            out["model_ready"] = False
    return out


def client_ip(request: Request) -> str:
    event = request.scope.get("aws.event") or {}
    ip = event.get("requestContext", {}).get("http", {}).get("sourceIp")
    if ip:
        return ip
    return request.client.host if request.client else "unknown"


class UploadReq(BaseModel):
    filename: str
    content_type: str
    size: int


class JobRef(BaseModel):
    job_id: str


class ComplaintReq(BaseModel):
    job_id: str
    line_no: int


def _done_job(job_id: str) -> Job:
    job = jobs.get_store().get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status != "done":
        raise HTTPException(409, "This check is not finished yet")
    return job


@app.post("/check")
def check(req: CheckRequest, request: Request) -> dict:
    if not limits.get_limiter().allow(client_ip(request)):
        raise HTTPException(429, "Too many checks from your network this hour. Please try again later.")
    return {"job_id": jobs.start_job(req)}


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> Job:
    job = jobs.get_store().get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


@app.post("/uploads")
def create_upload(body: UploadReq) -> dict:
    err = uploads.validate(body.content_type, body.size)
    if err:
        raise HTTPException(400, err)
    return uploads.presign(body.filename, body.content_type)


@app.post("/share")
def create_share(body: JobRef) -> dict:
    job = _done_job(body.job_id)
    token = share.save(job)
    return {"share_url": f"{os.environ.get('PUBLIC_APP_URL', '')}/s/{token}"}


@app.get("/s/{token}")
def get_share(token: str) -> Job:
    job = share.load_snapshot(token)
    if job is None:
        raise HTTPException(404, "Shared result not found")
    return job


@app.post("/complaint")
def create_complaint(body: ComplaintReq) -> dict:
    job = _done_job(body.job_id)
    finding = next((c for c in (job.result.charges if job.result else []) if c.line_no == body.line_no), None)
    if finding is None:
        raise HTTPException(404, "Line not found")
    return complaint.build(job, finding)
