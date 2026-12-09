"""YouTube captions via youtube-transcript-api 1.x."""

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
    except RequestBlocked:  # also IpBlocked (subclass)
        raise ValueError("transcript_unavailable") from None
    except CouldNotRetrieveTranscript:
        raise ValueError("no_captions") from None
    except Exception:
        raise ValueError("transcript_unavailable") from None
    segs = [
        Segment(seg_id=f"s{i}", text=t, start_s=st)
        for i, (t, st) in enumerate(((t, s) for t, s in rows if t), 1)
    ]
    if not segs:
        raise ValueError("no_captions")
    return InputText(kind="youtube", source_url=url, segments=segs)
