"""PII-free share snapshots."""

import os
import secrets

from backend.common.models import Job

_mem: dict[str, str] = {}


def reset() -> None:
    _mem.clear()


def _s3():
    import boto3

    return boto3.client("s3")


def snapshot(job: Job) -> Job:
    snap = job.model_copy(deep=True)
    if snap.result and snap.result.bill_meta:
        snap.result.bill_meta.pharmacy_name = None
        snap.result.bill_meta.gstin = None
    return snap


def save(job: Job) -> str:
    token = secrets.token_urlsafe(16)
    body = snapshot(job).model_dump_json()
    bucket = os.environ.get("BUCKET")
    if bucket:
        _s3().put_object(Bucket=bucket, Key=f"shares/{token}.json", Body=body.encode(),
                         ContentType="application/json")
    else:
        _mem[token] = body
    return token


def load_snapshot(token: str) -> Job | None:
    bucket = os.environ.get("BUCKET")
    if bucket:
        s3 = _s3()
        try:
            obj = s3.get_object(Bucket=bucket, Key=f"shares/{token}.json")
        except s3.exceptions.NoSuchKey:
            return None
        return Job.model_validate_json(obj["Body"].read())
    raw = _mem.get(token)
    return Job.model_validate_json(raw) if raw else None
