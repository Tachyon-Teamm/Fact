"""Job storage and execution."""

import json
import logging
import os
import threading
import time
import uuid
from typing import Protocol

from backend.common.config import load
from backend.common.models import CheckRequest, Job, Step
from backend.pipeline.api import run_check

log = logging.getLogger(__name__)

FRIENDLY_ERROR = "Something went wrong while checking this. Please try again."


class JobStore(Protocol):
    def get(self, job_id: str) -> Job | None: ...
    def put(self, job: Job) -> None: ...


class MemoryJobStore:
    def __init__(self) -> None:
        self._d: dict[str, str] = {}
        self._lock = threading.Lock()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            raw = self._d.get(job_id)
        return Job.model_validate_json(raw) if raw else None

    def put(self, job: Job) -> None:
        with self._lock:
            self._d[job.job_id] = job.model_dump_json()


def _table():
    import boto3

    return boto3.resource("dynamodb").Table(os.environ["JOBS_TABLE"])


class DynamoJobStore:
    def get(self, job_id: str) -> Job | None:
        item = _table().get_item(Key={"pk": job_id}).get("Item")
        return Job.model_validate_json(item["job"]) if item else None

    def put(self, job: Job) -> None:
        ttl = int(time.time()) + int(load("limits")["job_ttl_days"]) * 86400
        _table().put_item(Item={"pk": job.job_id, "job": job.model_dump_json(), "ttl": ttl})


_store: JobStore | None = None


def get_store() -> JobStore:
    global _store
    if _store is None:
        _store = DynamoJobStore() if os.environ.get("STORE") == "dynamo" else MemoryJobStore()
    return _store


def reset() -> None:
    global _store
    _store = None


def _lambda():
    import boto3

    return boto3.client("lambda")


def run_job(job_id: str, req: CheckRequest) -> None:
    store = get_store()
    job = store.get(job_id) or Job(job_id=job_id, status="queued")
    job.status = "running"
    store.put(job)

    def report(step: Step) -> None:
        for i, s in enumerate(job.steps):
            if s.name == step.name:
                job.steps[i] = step
                break
        else:
            job.steps.append(step)
        store.put(job)

    try:
        job.result = run_check(req, report)
        job.status = "done"
    except Exception as e:  # noqa: BLE001
        log.error("job %s failed: %s", job_id, type(e).__name__)  # never log input text
        job.status = "error"
        job.error = INPUT_ERRORS.get(str(e), FRIENDLY_ERROR) if isinstance(e, ValueError) else FRIENDLY_ERROR
    store.put(job)


# B's readers raise ValueError(<code>); these are safe, fixed texts (never echo input).
INPUT_ERRORS = {
    "no_captions": "This video has no captions we can read. Paste what it says, or a web link, instead.",
    "transcript_unavailable": "We couldn't get this video's captions right now. Paste what it says, "
                              "or a web link, instead.",
}


def start_job(req: CheckRequest) -> str:
    job_id = uuid.uuid4().hex
    get_store().put(Job(job_id=job_id, status="queued"))
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        _lambda().invoke(
            FunctionName=os.environ["AWS_LAMBDA_FUNCTION_NAME"],
            InvocationType="Event",
            Payload=json.dumps({"fc_job": {"job_id": job_id, "req": req.model_dump()}}),
        )
    else:
        threading.Thread(target=run_job, args=(job_id, req), daemon=True).start()
    return job_id
