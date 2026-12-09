"""Fetch a web page and extract its main text, safely (no internal addresses)."""

import ipaddress
import socket
import time
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura

from backend.common import config
from backend.common.models import InputText, Segment
from backend.ingest import pdf
from backend.ingest.text import segments_from

USER_AGENT = "FactCheckBot/0.1"
TIMEOUT_S = 15.0
DEADLINE_S = 20.0
MAX_HOPS = 3
TEXT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")


class _Blocked(Exception):
    pass


def max_bytes() -> int:
    return int(config.load("limits")["max_upload_mb"]) * 1024 * 1024


def _error(url: str, msg: str) -> InputText:
    return InputText(kind="url", source_url=url, segments=[Segment(seg_id="error", text=msg)])


def _resolve(host: str) -> list[str]:
    return [i[4][0] for i in socket.getaddrinfo(host, None)]


_CGNAT = ipaddress.ip_network("100.64.0.0/10")


def _bad_ip(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return (
        (ip.version == 4 and ip in _CGNAT) or
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_reserved or ip.is_unspecified
    )


def _check(url: str) -> str:
    """Validate url; resolve ONCE and return the validated IP to connect to."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise _Blocked("Only http and https links can be read.")
    if p.username or p.password:
        raise _Blocked("This link cannot be read.")
    try:
        port = p.port
    except ValueError:
        raise _Blocked("This link cannot be read.") from None
    if port not in (None, 80, 443):
        raise _Blocked("This link cannot be read.")
    try:
        addrs = [p.hostname] if _is_ip(p.hostname) else _resolve(p.hostname)
    except OSError:
        raise _Blocked("Could not read this page (host not found).") from None
    if not addrs or any(_bad_ip(a) for a in addrs):
        raise _Blocked("This link cannot be read.")
    return addrs[0].split("%")[0]


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _fetch(c: httpx.Client, url: str) -> tuple[str, bytes, str]:
    """Return (content_type, body, final_url). Raises _Blocked with a user message."""
    cap = max_bytes()
    deadline = time.monotonic() + DEADLINE_S
    for _ in range(MAX_HOPS + 1):
        ip = _check(url)
        p = urlparse(url)
        host = p.hostname
        netloc = f"[{ip}]" if ":" in ip else ip
        if p.port:
            netloc += f":{p.port}"
        pinned = p._replace(netloc=netloc).geturl()
        host_hdr = f"[{host}]" if ":" in host else host
        if p.port:
            host_hdr += f":{p.port}"
        with c.stream(
            "GET",
            pinned,
            headers={"User-Agent": USER_AGENT, "Host": host_hdr},
            extensions={"sni_hostname": host},
            timeout=TIMEOUT_S,
        ) as r:
            if r.is_redirect:
                loc = r.headers.get("location")
                if not loc:
                    raise _Blocked("Could not read this page (bad redirect).")
                url = urljoin(url, loc)
                continue
            if r.status_code >= 400:
                raise _Blocked(f"Could not read this page (HTTP {r.status_code}).")
            ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
            if ctype not in TEXT_TYPES + ("application/pdf",):
                raise _Blocked("This link is not a web page or PDF.")
            clen = r.headers.get("content-length", "")
            if clen.isdigit() and int(clen) > cap:
                raise _Blocked("This page is too large to read.")
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf += chunk
                if len(buf) > cap:
                    raise _Blocked("This page is too large to read.")
                if time.monotonic() > deadline:
                    raise _Blocked("Could not read this page (too slow).")
            return ctype, bytes(buf), url
    raise _Blocked("Could not read this page (too many redirects).")


def read_url(url: str, client: httpx.Client | None = None) -> InputText:
    own = client is None
    c = client or httpx.Client(follow_redirects=False, timeout=TIMEOUT_S)
    try:
        ctype, body, final = _fetch(c, url)
    except _Blocked as e:
        return _error(url, str(e))
    except Exception:
        return _error(url, "Could not read this page (network error or timeout).")
    finally:
        if own:
            c.close()
    if ctype == "application/pdf":
        out = pdf.read_pdf(body)
        return out.model_copy(update={"source_url": url})
    html = body.decode("utf-8", errors="replace")
    try:
        text = trafilatura.extract(html, include_comments=False, include_tables=False)
        meta = trafilatura.extract_metadata(html)
    except Exception:
        text, meta = None, None
    if not text:
        return _error(url, "Could not find readable text on this page.")
    return InputText(
        kind="url", title=getattr(meta, "title", None), source_url=url, segments=segments_from(text)
    )
