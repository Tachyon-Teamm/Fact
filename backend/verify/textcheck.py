"""Quote checks, span checks and deep links (ENGINE §3, §6.2, §8.2; D-024, D-028).

Everything here is deterministic code: this is what stops an LLM from inventing a quote or a claim.

Matching rules:
1. Normalize both texts (NFKC, unified quotes and dashes, collapsed whitespace, lowercase).
2. An exact substring after normalizing is accepted.
3. Otherwise rapidfuzz `partial_ratio` must reach the threshold from `config/engine.json`, AND the matched
   window must carry the same negations and numbers as the quote. A fuzzy match may forgive a typo; it may
   never forgive "was announced" vs "was NOT announced" or "5000" vs "500".
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from urllib.parse import quote as urlquote

from rapidfuzz import fuzz

from backend.common.config import load

_QUOTES = dict.fromkeys(map(ord, "‘’‚‛′`´"), "'") | dict.fromkeys(map(ord, "“”„‟″«»"), '"')
_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_DIGITS = {ord(c): str(i) for script in ("०१२३४५६७८९", "০১২৩৪৫৬৭৮৯", "੦੧੨੩੪੫੬੭੮੯", "૦૧૨૩૪૫૬૭૮૯",
                                          "௦௧௨௩௪௫௬௭௮௯", "౦౧౨౩౪౫౬౭౮౯", "೦೧೨೩೪೫೬೭೮೯", "൦൧൨൩൪൫൬൭൮൯")
           for i, c in enumerate(script)}  # Indian-script digits → ASCII, so "५०००" == "5000"
_TRANSLATE = _QUOTES | _DASHES | _DIGITS

# English + Hindi negations and "fake" words. Normalized below, so composed/decomposed nukta forms both match.
_NEGATION_WORDS = (
    "not", "no", "never", "nor", "none", "nobody", "nothing", "neither", "cannot", "without",
    "fake", "false", "untrue", "incorrect", "denied", "denies", "deny",
    "नहीं", "नही", "न", "ना", "मत", "बिना", "फर्जी", "फ़र्ज़ी", "झूठा", "झूठी", "झूठ", "गलत", "ग़लत",
    "भ्रामक", "असत्य",
)
_TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_][\w\u0900-\u0DFF']*", re.UNICODE)


def _norm_char(ch: str) -> str:
    out = unicodedata.normalize("NFKC", ch).translate(_TRANSLATE).lower()
    return " " if out.isspace() else out


def _normalize_with_map(s: str) -> tuple[str, list[int]]:
    """Normalized text plus, for each normalized char, the index of the original char it came from."""
    chars: list[str] = []
    origin: list[int] = []
    for i, ch in enumerate(s):
        for out in _norm_char(ch):
            if out == " " and (not chars or chars[-1] == " "):
                continue  # collapse runs of whitespace and drop leading whitespace
            chars.append(out)
            origin.append(i)
    while chars and chars[-1] == " ":
        chars.pop()
        origin.pop()
    return "".join(chars), origin


def normalize(s: str) -> str:
    """NFKC, unify quotes, dashes and Indian-script digits, collapse whitespace, lowercase."""
    return _normalize_with_map(s)[0]


_NEGATIONS = frozenset(normalize(w) for w in _NEGATION_WORDS)


def _is_word_char(c: str) -> bool:
    # Devanagari and other Indic vowel signs are combining marks, not alnum: still part of the word.
    return c.isalnum() or unicodedata.category(c) in ("Mn", "Mc")


def _guard_tokens(norm: str) -> Counter:
    """Negations and numbers: the tokens a fuzzy match is never allowed to change."""
    out: Counter = Counter()
    for tok in _TOKEN.findall(norm):
        if tok[0].isdigit():
            out[tok.replace(",", "")] += 1
        elif tok in _NEGATIONS or tok.endswith("n't"):
            out["<neg>"] += 1
    return out


def _match(needle: str, haystack: str, min_score: int, min_words: int) -> tuple[bool, int, int]:
    """Find `needle` in `haystack`; offsets are into the ORIGINAL haystack. (False, 0, 0) if not found."""
    n_norm = normalize(needle)
    h_norm, origin = _normalize_with_map(haystack)
    if not n_norm or not h_norm or len(n_norm.split()) < min_words:
        return False, 0, 0

    pos = h_norm.find(n_norm)
    if pos >= 0:
        start, end = pos, pos + len(n_norm)
    else:
        if len(n_norm) > len(h_norm):
            return False, 0, 0  # a quote longer than its passage cannot be "in" the passage
        al = fuzz.partial_ratio_alignment(n_norm, h_norm)
        if al is None or al.score < min_score or al.dest_end <= al.dest_start:
            return False, 0, 0
        start, end = _widen_to_words(h_norm, al.dest_start, al.dest_end)
        if _guard_tokens(h_norm[start:end]) != _guard_tokens(n_norm):
            return False, 0, 0
    if _negated_just_before(h_norm, start):
        return False, 0, 0  # e.g. "scheme has been announced" cut out of "NO such scheme has been announced"
    return True, origin[start], origin[end - 1] + 1


def _widen_to_words(s: str, start: int, end: int) -> tuple[int, int]:
    while start > 0 and _is_word_char(s[start - 1]):
        start -= 1
    while end < len(s) and _is_word_char(s[end]):
        end += 1
    return start, end


_SENTENCE_END = re.compile(r"[.!?:;\n।]")


def _negated_just_before(s: str, start: int, n_words: int = 3) -> bool:
    """True if a negation sits in the last few words before `start`, inside the same sentence."""
    before = _SENTENCE_END.split(s[:start])[-1]
    tail = _TOKEN.findall(before)[-n_words:]
    return any(t in _NEGATIONS or t.endswith("n't") for t in tail)


def verify_quote(quote: str, passage_text: str) -> tuple[bool, int, int]:
    """(verified, char_start, char_end) of the quote inside passage_text.

    Use `passage_text[char_start:char_end]` as the quote you show: it is the source's own wording.
    """
    cfg = load("engine")
    return _match(quote, passage_text, cfg["quote_match_min"], cfg.get("quote_min_words", 3))


def verify_span(span: str, input_text: str) -> bool:
    """True if the claim's "You said" span really appears in the user's input (D-028)."""
    cfg = load("engine")
    return _match(span, input_text, cfg["span_match_min"], cfg.get("span_min_words", 3))[0]


def _fragment_encode(text: str) -> str:
    # Text fragments reserve "-", "," and "&" as syntax, so they must be percent-encoded too.
    return urlquote(text, safe="").replace("-", "%2D")


def deep_link(url: str, quote: str, page: int | None = None) -> str:
    """A link that opens at the quoted sentence (D-024).

    - PDFs (or any passage with a page number): `url#page=N`
    - HTML: a URL text fragment. Up to 8 words → `#:~:text=<words>`; longer quotes use the range form
      `#:~:text=<first 4 words>,<last 4 words>` so the browser highlights the whole quote.
    """
    base = url.split("#", 1)[0]
    is_pdf = base.lower().split("?", 1)[0].endswith(".pdf")
    if page is not None or is_pdf:
        return f"{base}#page={page}" if page is not None else base
    words = " ".join(quote.split()).split(" ")
    words = [w for w in words if w]
    if not words:
        return base
    if len(words) <= 8:
        frag = _fragment_encode(" ".join(words))
    else:
        frag = f"{_fragment_encode(' '.join(words[:4]))},{_fragment_encode(' '.join(words[-4:]))}"
    return f"{base}#:~:text={frag}"
