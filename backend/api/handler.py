"""Lambda entry point."""

from mangum import Mangum

from backend.api.app import app
from backend.api.jobs import run_job
from backend.common.models import CheckRequest


def handler(event, context):
    job = event.get("fc_job") if isinstance(event, dict) else None
    if job:
        run_job(job["job_id"], CheckRequest.model_validate(job["req"]))
        return {"ok": True}
    return Mangum(app)(event, context)
