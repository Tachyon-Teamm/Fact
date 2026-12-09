"""S3 presigned POST for uploads."""

import os
import re
import uuid

from backend.common.config import load


def _s3():
    import boto3

    return boto3.client("s3")


def safe_name(name: str) -> str:
    base = re.split(r"[\\/]", name)[-1]
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).lstrip(".")
    return base[:100] or "file"


def validate(content_type: str, size: int) -> str | None:
    cfg = load("limits")
    if content_type not in cfg["upload_types"]:
        return f"File type not allowed. Allowed types: {', '.join(cfg['upload_types'])}."
    if size < 1 or size > cfg["max_upload_mb"] * 1024 * 1024:
        return f"File too large. The limit is {cfg['max_upload_mb']} MB."
    return None


def presign(filename: str, content_type: str) -> dict:
    key = f"uploads/{uuid.uuid4().hex}/{safe_name(filename)}"
    bucket = os.environ.get("BUCKET")
    if not bucket:
        return {"upload_key": key, "url": "local", "fields": {}}
    max_bytes = load("limits")["max_upload_mb"] * 1024 * 1024
    post = _s3().generate_presigned_post(
        Bucket=bucket,
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[["content-length-range", 1, max_bytes], {"Content-Type": content_type}],
        ExpiresIn=600,
    )
    return {"upload_key": key, "url": post["url"], "fields": post["fields"]}
