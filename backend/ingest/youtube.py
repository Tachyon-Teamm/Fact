"""YouTube captions via youtube-transcript-api 1.x; Gemini reads the video when YouTube blocks cloud IPs."""

import json
import logging
import os
from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import CouldNotRetrieveTranscript, RequestBlocked, YouTubeTranscriptApi

from backend.common.models import InputText, Segment

_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtu.be"}
LANGS = ["en", "hi"]


def video_id(url: str) -> str | None:
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if host not in _HOSTS:
        return None
    if host.endswith("youtu.be"):
        vid = p.path.strip("/").split("/")[0]
    elif p.path.startswith(("/shorts/", "/embed/", "/live/")):
        vid = p.path.split("/")[2] if len(p.path.split("/")) > 2 else ""
    else:
        vid = (parse_qs(p.query).get("v") or [""])[0]
    return vid or None


def is_youtube(url: str) -> bool:
    return video_id(url) is not None


def read_youtube(url: str) -> InputText:
    vid = video_id(url)
    if not vid:
        raise ValueError("no_captions")
    try:
        snippets = YouTubeTranscriptApi().fetch(vid, languages=LANGS)
        rows = [(" ".join(str(s.text).split()), float(s.start)) for s in snippets]
    except CouldNotRetrieveTranscript as e:
        # RequestBlocked/IpBlocked (AWS IPs) are subclasses: try Gemini, which reads YouTube links directly
        rows = _gemini_transcript(url)
        if rows is None:
            raise ValueError("transcript_unavailable" if isinstance(e, RequestBlocked) else "no_captions") from None
    except Exception:
        rows = _gemini_transcript(url)
        if rows is None:
            raise ValueError("transcript_unavailable") from None
    segs = [
        Segment(seg_id=f"s{i}", text=t, start_s=st)
        for i, (t, st) in enumerate(_merge(rows), 1)
    ]
    if not segs:
        raise ValueError("no_captions")
    return InputText(kind="youtube", source_url=url, segments=segs)


GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "start_s": {"type": "number"}, "text": {"type": "string"}}, "required": ["start_s", "text"]}}
_ASK = ("Transcribe the speech in this video verbatim, in its original language. Return JSON: a list of "
        "sentences, each with start_s (seconds from the start) and text. Do not summarise or add anything.")


def _gemini_transcript(url: str, http=None) -> list[tuple[str, float]] | None:
    """Verbatim transcript from Gemini, or None when no GEMINI_API_KEY or the call fails."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    import httpx

    model = os.environ.get("FC_VIDEO_MODEL", "gemini-3.5-flash-lite")
    body = {"contents": [{"parts": [{"file_data": {"file_uri": url}}, {"text": _ASK}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": _SCHEMA,
                                 "temperature": 0}}
    try:
        client = http or httpx.Client(timeout=120.0)
        r = client.post(GEMINI_URL.format(model=model), json=body, headers={"x-goog-api-key": key})
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        items = json.loads("".join(p.get("text", "") for p in parts))
        return [(" ".join(str(i["text"]).split()), float(i["start_s"])) for i in items]
    except Exception as e:  # noqa: BLE001
        from backend.verify.llm import _http_detail

        logging.getLogger(__name__).warning("gemini transcript failed: %s %s", type(e).__name__, _http_detail(e))
        return None


def _merge(rows: list[tuple[str, float]], size: int = 200) -> list[tuple[str, float]]:
    """Auto-captions arrive as tiny unpunctuated fragments: join them into ~sentence-sized segments
    (each keeps the start time of its first fragment) so claim extraction can read them. Drops [Music]-style tags."""
    out: list[tuple[str, float]] = []
    buf: list[str] = []
    start: float | None = None
    for text, st in rows:
        if not text or (text.startswith("[") and text.endswith("]")):
            continue
        if start is None:
            start = st
        buf.append(text)
        if len(" ".join(buf)) >= size or text.rstrip().endswith((".", "?", "!")):
            joined = " ".join(buf)
            out.append((joined if joined.rstrip().endswith((".", "?", "!")) else joined + ".", start))
            buf, start = [], None
    if buf and start is not None:
        joined = " ".join(buf)
        out.append((joined if joined.rstrip().endswith((".", "?", "!")) else joined + ".", start))
    return out
