"""Redaction of personal data (patient/doctor names, phones, emails). Never logs values."""

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<![\w])(?:\+?91[\s-]?)?0?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_STOP = r"(?!(?:patient|doctor|dr|pt|prescribed|ref|name|consultant|customer)\b)"
_WORD = _STOP + r"[A-Za-z][A-Za-z.'-]*"
_DR = re.compile(rf"\b(?:dr|doctor)\b\.?\s+(?:{_WORD}\s*){{1,3}}", re.I)
_LABELED = re.compile(
    r"\b(?:patient(?:\s*name)?|pt\.?(?:\s*name)?|customer(?:\s*name)?|name|doctor|dr\.?"
    r"|prescribed\s+by|ref\.?\s*by|consultant)\s*[:\-]\s*(?:" + _WORD + r"\s*){1,3}", re.I)
_LANDLINE = re.compile(r"(?<!\d)0\d{2,4}[\s-]?\d{3,4}[\s-]?\d{4}(?!\d)")
_LABEL = re.compile(
    r"\b(?:patient|prescribed\s+by|doctor|dr\.?|customer|receiver|name)\b", re.I)
NAME_TYPES = {"RECEIVER_NAME", "CUSTOMER_NAME", "NAME", "PATIENT_NAME", "DOCTOR_NAME"}
MASK = "[redacted]"


def is_personal_field(type_text: str, label_text: str) -> bool:
    t = (type_text or "").upper()
    if t == "VENDOR_NAME":
        return False
    return t in NAME_TYPES or bool(_LABEL.search(label_text or ""))


def redact_text(s: str, names: frozenset[str] | set[str] = frozenset()) -> str:
    """Mask emails, phones, 'Dr. X' and the given known personal names."""
    for n in sorted(names, key=len, reverse=True):
        if n.strip():
            s = re.sub(re.escape(n.strip()), MASK, s, flags=re.I)
            for part in ([] if re.match(r"(?i)(dr|doctor)\b", n.strip()) else n.split()):
                if len(part) > 2:
                    s = re.sub(rf"\b{re.escape(part)}\b", MASK, s, flags=re.I)
    s = _EMAIL.sub(MASK, s)
    s = _LABELED.sub(MASK + " ", s)
    s = _DR.sub(MASK + " ", s)
    s = _LANDLINE.sub(MASK, s)
    s = _PHONE.sub(MASK, s)
    s = re.sub(r"(?:\+?91[\s-]?)?\b\d{5}[\s-]?\d{5}\b", MASK, s)
    s = re.sub(r"(?:\[redacted\]\s*){2,}", MASK + " ", s)
    return re.sub(r"\s+", " ", s).strip(" -,;:")
