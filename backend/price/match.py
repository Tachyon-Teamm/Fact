"""Bill line → reference key (ARCHITECTURE §8.7 steps 1–2). Pure code.

Key format (agreed with B, data/reference/india/README.md): `generic|strength|form`, lowercase, e.g.
`paracetamol|650mg|tablet`.

Safety rule: names may match fuzzily, but strength and form must match exactly. "Paracetamol 500" must never
pick up the ceiling price for 650 mg.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from rapidfuzz import fuzz, process

from backend.common.config import load

REFERENCE_DIR = Path(__file__).resolve().parents[2] / "data" / "reference" / "india"

_FORMS = {
    "tablet": ("tab", "tabs", "tablet", "tablets", "tb"),
    "capsule": ("cap", "caps", "capsule", "capsules"),
    "syrup": ("syp", "syr", "syrup"),
    "suspension": ("susp", "suspension"),
    "injection": ("inj", "injection", "vial", "amp", "ampoule"),
    "drops": ("drop", "drops", "gtt"),
    "cream": ("cream", "crm"),
    "ointment": ("oint", "ointment"),
    "gel": ("gel",),
    "inhaler": ("inhaler", "rotacap", "rotacaps"),
}
_FORM_OF = {alias: form for form, aliases in _FORMS.items() for alias in aliases}
_STRENGTH = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|ug|g|gm|ml|iu|%)(?![a-z])", re.IGNORECASE)
_BARE_NUMBER = re.compile(r"(?<![\d.])(\d{2,4})(?![\d.])")
_PACK = [
    re.compile(r"(\d+)\s*[x×]\s*(\d+)", re.IGNORECASE),        # 10x15 → 15 per pack (strips × units)
    re.compile(r"(\d+)\s*'?\s*s\b", re.IGNORECASE),             # 15's, 15 s
    re.compile(r"(?:strip|pack|box)\s*of\s*(\d+)", re.IGNORECASE),
    # deliberately NOT "<n> tabs": "Dolo 650 Tab" would read as a pack of 650
]
_NOISE = re.compile(r"[^a-z0-9 ]+")


@dataclass
class ParsedLine:
    name: str  # brand or generic words, lowercase, no strength/form/pack
    strength: str | None  # "650mg"
    form: str | None  # "tablet"
    pack: int | None  # units per pack, if printed in the name


def _fmt_number(x: str) -> str:
    v = float(x)
    return str(int(v)) if v.is_integer() else str(v)


def normalize_strength(value: str, unit: str) -> str:
    unit = unit.lower().replace("µg", "mcg").replace("ug", "mcg").replace("gm", "g")
    return f"{_fmt_number(value)}{unit}"


def parse_line(raw: str) -> ParsedLine:
    """'Dolo 650 Tab 15's' → ParsedLine('dolo', '650mg', 'tablet', 15)."""
    text = raw.lower().replace("[sample]", " ")
    pack = None
    for pat in _PACK:
        m = pat.search(text)
        if m:
            pack = int(m.groups()[-1])
            text = text[: m.start()] + " " + text[m.end():]
            break

    strength = None
    m = _STRENGTH.search(text)
    if m:
        strength = normalize_strength(m.group(1), m.group(2))
        text = text[: m.start()] + " " + text[m.end():]
        text = _STRENGTH.sub(" ", text)  # further quantities (e.g. "60 ml" bottle volume) are not the name

    words = _NOISE.sub(" ", text).split()
    form = next((_FORM_OF[w] for w in words if w in _FORM_OF), None)
    words = [w for w in words if w not in _FORM_OF]

    if strength is None:  # "Dolo 650": a bare 2–4 digit number on a solid dose is milligrams
        for i, w in enumerate(words):
            if _BARE_NUMBER.fullmatch(w) and (form in (None, "tablet", "capsule")):
                strength = f"{int(w)}mg"
                words.pop(i)
                break
    name = " ".join(w for w in words if not w.isdigit())
    return ParsedLine(name=name, strength=strength, form=form, pack=pack)


def split_key(key: str) -> tuple[str, str, str]:
    generic, strength, form = (key.split("|") + ["", "", ""])[:3]
    return generic, strength, form


@dataclass
class Reference:
    """Official reference data, loaded from B's JSON files. Missing files load as empty."""

    ceiling: dict[str, dict] = field(default_factory=dict)  # key → nppa record
    brands: dict[str, dict] = field(default_factory=dict)  # brand (lowercase) → {key, mrp_per_unit?, …}
    median: dict[str, dict] = field(default_factory=dict)  # key → {median_mrp_per_unit, …}
    jan_aushadhi: dict[str, dict] = field(default_factory=dict)  # key → cheapest record
    gst: list[dict] = field(default_factory=list)  # [{hsn_prefix, rate, …}]

    @property
    def keys(self) -> set[str]:
        return set(self.ceiling) | set(self.median) | set(self.jan_aushadhi) | {
            b["key"] for b in self.brands.values() if b.get("key")}

    @classmethod
    def from_dir(cls, path: Path) -> Reference:
        def read(name: str) -> list[dict]:
            f = path / name
            return json.loads(f.read_text()) if f.exists() else []

        ref = cls()
        ref.ceiling = {r["key"].lower(): r for r in read("nppa_ceiling.json")}
        ref.brands = {r["brand"].lower(): r for r in read("mrp_brands.json") if r.get("brand")}
        ref.median = {r["key"].lower(): r for r in read("mrp_median.json")}
        for r in read("jan_aushadhi.json"):
            k = r["key"].lower()
            if k not in ref.jan_aushadhi or r["unit_price"] < ref.jan_aushadhi[k]["unit_price"]:
                ref.jan_aushadhi[k] = r
        ref.gst = read("gst_rates.json")
        return ref


@cache
def default_reference() -> Reference:
    return Reference.from_dir(REFERENCE_DIR)


@dataclass
class Match:
    key: str | None
    score: float
    brand: str | None = None  # set when matched through the brand table
    parsed: ParsedLine | None = None


def match_line(raw: str, ref: Reference) -> Match:
    """Brand first, then generic. Strength and form must agree exactly with the key."""
    min_score = load("engine")["price"]["match_min"]
    parsed = parse_line(raw)
    if not parsed.name:
        return Match(None, 0.0, parsed=parsed)

    def compatible(key: str) -> bool:
        _, strength, form = split_key(key)
        if parsed.strength and strength and parsed.strength != strength:
            return False
        if parsed.form and form and parsed.form != form:
            return False
        return bool(parsed.strength) or not strength  # a key with a strength needs one on the bill line

    # 1) brand table: "dolo" → paracetamol|650mg|tablet
    brand_choices = {b: r for b, r in ref.brands.items() if r.get("key") and compatible(r["key"].lower())}
    if brand_choices:
        hit = process.extractOne(parsed.name, list(brand_choices), scorer=fuzz.token_set_ratio)
        if hit and hit[1] >= min_score:
            return Match(brand_choices[hit[0]]["key"].lower(), float(hit[1]), brand=hit[0], parsed=parsed)

    # 2) generic name inside the key
    by_generic: dict[str, list[str]] = {}
    for key in ref.keys:
        if compatible(key):
            by_generic.setdefault(split_key(key)[0], []).append(key)
    if by_generic:
        hit = process.extractOne(parsed.name, list(by_generic), scorer=fuzz.token_set_ratio)
        if hit and hit[1] >= min_score:
            keys = by_generic[hit[0]]
            exact = [k for k in keys if (not parsed.form or split_key(k)[2] == parsed.form)]
            if len(exact) == 1 or len(keys) == 1:
                return Match((exact or keys)[0], float(hit[1]), parsed=parsed)
    return Match(None, 0.0, parsed=parsed)
