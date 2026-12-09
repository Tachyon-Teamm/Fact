"""OWNER: B. Public interface: read any input into text (ENGINE §3)."""

import os

from backend.common.models import CheckRequest, InputText
from backend.ingest import image, pdf, text, url, youtube


def load_upload(key: str) -> bytes:
    """Read an uploaded object from S3 (bucket from UPLOAD_BUCKET). Tests monkeypatch this."""
    import boto3

    obj = boto3.client("s3").get_object(Bucket=os.environ["UPLOAD_BUCKET"], Key=key)
    return obj["Body"].read()


def read_input(req: CheckRequest) -> InputText:
    """text | image | pdf | any URL | YouTube → InputText (ENGINE §3). Set is_bill=True for bills."""
    if req.url:
        if youtube.is_youtube(req.url):
            return youtube.read_youtube(req.url)
        return url.read_url(req.url)
    if req.upload_key:
        data = load_upload(req.upload_key)
        ct = (req.content_type or "").lower()
        if "pdf" in ct or req.upload_key.lower().endswith(".pdf"):
            return pdf.read_pdf(data)
        return image.read_image(data)
    return text.read_text(req.text or "")
