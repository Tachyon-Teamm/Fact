"""PDF text layer via pypdf. Scanned PDFs (no text) return no segments."""

import io

from pypdf import PdfReader

from backend.common import config
from backend.common.models import InputText, Segment
from backend.ingest.text import is_bill_text, split_sentences


MAX_PAGES = 50


def read_pdf(data: bytes) -> InputText:
    if len(data) > int(config.load("limits")["max_upload_mb"]) * 1024 * 1024:
        return InputText(
            kind="pdf", segments=[Segment(seg_id="error", text="This PDF is too large to read.")]
        )
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in reader.pages[:MAX_PAGES]]  # truncate, never raise
    except Exception:
        return InputText(
            kind="pdf", segments=[Segment(seg_id="error", text="Could not read this PDF.")]
        )
    segs: list[Segment] = []
    for n, pt in enumerate(pages, 1):
        for s in split_sentences(pt):
            segs.append(Segment(seg_id=f"s{len(segs) + 1}", text=s, page=n))
    return InputText(kind="pdf", segments=segs, is_bill=is_bill_text("\n".join(pages)))
