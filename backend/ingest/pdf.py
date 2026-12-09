"""PDF text layer via pypdf. Scanned PDFs (no text) return no segments."""

import io

from pypdf import PdfReader

from backend.common.models import InputText, Segment
from backend.ingest.text import is_bill_text, split_sentences


def read_pdf(data: bytes) -> InputText:
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in reader.pages]
    except Exception:
        return InputText(
            kind="pdf", segments=[Segment(seg_id="error", text="Could not read this PDF.")]
        )
    segs: list[Segment] = []
    for n, pt in enumerate(pages, 1):
        for s in split_sentences(pt):
            segs.append(Segment(seg_id=f"s{len(segs) + 1}", text=s, page=n))
    return InputText(kind="pdf", segments=segs, is_bill=is_bill_text("\n".join(pages)))
