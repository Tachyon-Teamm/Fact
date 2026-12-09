"""Pasted text: strip forward headers, split sentences, detect bills."""

import re

from backend.common.models import InputText, Segment

_FORWARD_RE = re.compile(
    r"^\s*[\[(]?\s*forwarded(\s+many\s+times|\s+as\s+received)?\s*[\])]?\s*:?\s*$", re.I
)
_SENT_RE = re.compile(r"(?<=[.!?।॥])\s+")

_GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
_PHARMACY_RE = re.compile(r"pharmacy|pharma\b|chemist|medical\s+store|medicos|drug\s*store", re.I)
_LICENCE_RE = re.compile(r"\b(?:D\.?\s?L\.?|drug\s+licen[cs]e)\s*(?:no\.?)?\s*[:\-]?\s*[\w\-/]*\d", re.I)
_ITEM_RE = re.compile(r"[A-Za-z].*\d+\.\d{2}\s*$")
_SUMMARY_RE = re.compile(r"total|tax|gst|discount|round|paid|change|balance", re.I)


def strip_forwarded(raw: str) -> str:
    return "\n".join(ln for ln in raw.splitlines() if not _FORWARD_RE.match(ln))


def split_sentences(raw: str) -> list[str]:
    out: list[str] = []
    for line in strip_forwarded(raw).splitlines():
        for s in _SENT_RE.split(line.strip()):
            s = s.strip()
            if s:
                out.append(s)
    return out


def is_bill_text(raw: str) -> bool:
    """2+ expense line items AND (GSTIN | pharmacy keyword | drug licence number)."""
    items = sum(1 for ln in raw.splitlines() if _ITEM_RE.search(ln) and not _SUMMARY_RE.search(ln))
    if items < 2:
        return False
    return bool(_GSTIN_RE.search(raw) or _PHARMACY_RE.search(raw) or _LICENCE_RE.search(raw))


def segments_from(raw: str, **extra) -> list[Segment]:
    return [Segment(seg_id=f"s{i}", text=s, **extra) for i, s in enumerate(split_sentences(raw), 1)]


def read_text(raw: str) -> InputText:
    return InputText(kind="text", segments=segments_from(raw))
