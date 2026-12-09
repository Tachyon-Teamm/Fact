"""Images via Textract DetectDocumentText. Client is injected or created lazily."""

from backend.common.models import InputText
from backend.ingest.text import is_bill_text, segments_from

_client = None


def _default_client():
    global _client
    if _client is None:
        import boto3

        _client = boto3.client("textract")
    return _client


def read_image(data: bytes, client=None) -> InputText:
    c = client or _default_client()
    resp = c.detect_document_text(Document={"Bytes": data})
    lines = [b["Text"] for b in resp.get("Blocks", []) if b.get("BlockType") == "LINE" and b.get("Text")]
    joined = "\n".join(lines)
    return InputText(kind="image", segments=segments_from(joined), is_bill=is_bill_text(joined))
