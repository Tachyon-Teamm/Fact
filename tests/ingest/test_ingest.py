"""Offline tests for B4 input readers. No network, no AWS."""

import httpx
import pytest

from backend.common.models import CheckRequest
from backend.ingest import api, image, pdf, text, url, youtube


def req(**kw):
    return CheckRequest(client_id="c1", **kw)


# ---------- text ----------
def test_forward_header_stripped_two_sentences():
    raw = "Forwarded many times\nDrinking hot water cures cancer. Share with everyone!"
    out = api.read_input(req(text=raw))
    assert out.kind == "text"
    assert [s.text for s in out.segments] == [
        "Drinking hot water cures cancer.",
        "Share with everyone!",
    ]
    assert [s.seg_id for s in out.segments] == ["s1", "s2"]


def test_forwarded_plain_header_stripped():
    out = api.read_input(req(text="Forwarded\nThe sky is blue."))
    assert [s.text for s in out.segments] == ["The sky is blue."]


def test_hindi_danda_and_mixed_script():
    out = api.read_input(req(text="यह खबर झूठ है। सरकार ने 5000 रुपये दिए! Is it true? ok"))
    texts = [s.text for s in out.segments]
    assert texts[0] == "यह खबर झूठ है।"
    assert texts[1] == "सरकार ने 5000 रुपये दिए!"
    assert texts[2] == "Is it true?"
    assert texts[3] == "ok"


def test_empty_text_gives_no_segments():
    assert api.read_input(req(text="   ")).segments == []


# ---------- bill rule ----------
BILL = "Paracetamol 500mg 2 x 15.00\nAmoxicillin 250mg 1 x 40.00\nGSTIN 27ABCDE1234F1Z5"


def test_is_bill_gstin():
    assert text.is_bill_text(BILL)


def test_is_bill_pharmacy_keyword():
    assert text.is_bill_text("Apollo Pharmacy\nCrocin 1 x 30.00\nDolo 650 1 x 25.00")


def test_is_bill_drug_licence():
    assert text.is_bill_text("D.L. No. 20-B/123\nCrocin 1 x 30.00\nDolo 650 1 x 25.00")


def test_not_bill_one_item_or_no_marker():
    assert not text.is_bill_text("Pharmacy\nCrocin 1 x 30.00")
    assert not text.is_bill_text("Crocin 1 x 30.00\nDolo 650 1 x 25.00")
    assert not text.is_bill_text("Hot water cures cancer. Pharmacy GSTIN 27ABCDE1234F1Z5")


# ---------- url ----------
HTML = """<html><head><title>Scheme News</title></head><body>
<nav><a href="/">Home</a> <a href="/about">About Us Menu Login</a></nav>
<article><h1>Scheme News</h1>
<p>The ministry announced a new health scheme for rural women on Monday. It covers
free screening for 30 million people across the country, officials said.</p>
<p>Enrollment opens next month at all district hospitals and health centres.</p></article>
<footer>Copyright footer junk</footer></body></html>"""


def client_for(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_url_main_text_not_nav():
    seen = {}

    def h(request):
        seen["ua"] = request.headers["user-agent"]
        return httpx.Response(200, text=HTML, headers={"content-type": "text/html"})

    out = url.read_url("https://example.com/a", client=client_for(h))
    assert out.kind == "url" and out.source_url == "https://example.com/a"
    joined = " ".join(s.text for s in out.segments)
    assert "health scheme for rural women" in joined
    assert "Menu Login" not in joined
    assert seen["ua"] == "FactCheckBot/0.1"


def test_url_403_error_segment():
    out = url.read_url("https://example.com/x", client=client_for(lambda r: httpx.Response(403)))
    assert out.kind == "url"
    assert out.segments[0].seg_id == "error"
    assert "403" in out.segments[0].text


def test_url_timeout_error_segment():
    def h(request):
        raise httpx.ConnectTimeout("slow")

    out = url.read_url("https://example.com/x", client=client_for(h))
    assert out.segments[0].seg_id == "error"


def test_url_bad_scheme_rejected():
    out = url.read_url("file:///etc/passwd", client=client_for(lambda r: httpx.Response(200)))
    assert out.segments[0].seg_id == "error"


# ---------- youtube ----------
@pytest.mark.parametrize(
    "u",
    [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42s",
        "https://youtu.be/dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ?t=10",
        "https://www.youtube.com/shorts/dQw4w9WgXcQ",
        "https://m.youtube.com/watch?feature=share&v=dQw4w9WgXcQ",
    ],
)
def test_youtube_id_forms(u):
    assert youtube.video_id(u) == "dQw4w9WgXcQ"
    assert youtube.is_youtube(u)


def test_not_youtube():
    assert not youtube.is_youtube("https://example.com/watch?v=dQw4w9WgXcQ")
    assert not youtube.is_youtube("https://notyoutube.com/x")


class Snip:
    def __init__(self, t, s):
        self.text, self.start = t, s


def test_youtube_transcript_start_s(monkeypatch):
    class Api:
        def fetch(self, vid, languages=None):
            assert vid == "dQw4w9WgXcQ"
            assert "en" in languages and "hi" in languages
            return [Snip("Vaccines are safe.", 1.5), Snip("They save lives!", 7.25)]

    monkeypatch.setattr(youtube, "YouTubeTranscriptApi", Api)
    out = api.read_input(req(url="https://youtu.be/dQw4w9WgXcQ"))
    assert out.kind == "youtube"
    assert [(s.text, s.start_s) for s in out.segments] == [
        ("Vaccines are safe.", 1.5),
        ("They save lives!", 7.25),
    ]


def test_youtube_no_captions(monkeypatch):
    from youtube_transcript_api import TranscriptsDisabled

    class Api:
        def fetch(self, vid, languages=None):
            raise TranscriptsDisabled(vid)

    monkeypatch.setattr(youtube, "YouTubeTranscriptApi", Api)
    with pytest.raises(ValueError, match="no_captions"):
        api.read_input(req(url="https://youtu.be/dQw4w9WgXcQ"))


# ---------- pdf ----------
def make_pdf(pages):
    objs = []
    n = len(pages)
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n))
    objs.append("<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {n} >>")
    for i, t in enumerate(pages):
        c = 4 + 2 * i
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {c} 0 R "
            f"/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>"
        )
        stream = f"BT /F1 12 Tf 50 700 Td ({t}) Tj ET"
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out = b"%PDF-1.4\n"
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    x = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF".encode()
    return out


def test_pdf_pages(monkeypatch):
    data = make_pdf(["Page one claim. Second one here.", "Page two says something."])
    monkeypatch.setattr(api, "load_upload", lambda key: data)
    out = api.read_input(req(upload_key="u/1.pdf", content_type="application/pdf"))
    assert out.kind == "pdf"
    assert {s.page for s in out.segments} == {1, 2}
    assert [s.page for s in out.segments] == [1, 1, 2]
    assert len({s.seg_id for s in out.segments}) == 3


def test_pdf_without_text_layer_is_empty():
    assert pdf.read_pdf(make_pdf(["", ""])).segments == []


def test_pdf_garbage_bytes_no_raise():
    out = pdf.read_pdf(b"not a pdf")
    assert out.kind == "pdf" and out.segments[0].seg_id == "error"


# ---------- image ----------
class FakeTextract:
    def __init__(self):
        self.calls = []

    def detect_document_text(self, Document):
        self.calls.append(Document)
        return {
            "Blocks": [
                {"BlockType": "PAGE"},
                {"BlockType": "LINE", "Text": "Apollo Pharmacy"},
                {"BlockType": "WORD", "Text": "Apollo"},
                {"BlockType": "LINE", "Text": "Crocin 1 x 30.00"},
                {"BlockType": "LINE", "Text": "Dolo 650 1 x 25.00"},
            ]
        }


def test_image_textract_bill(monkeypatch):
    fake = FakeTextract()
    out = image.read_image(b"\x89PNG", client=fake)
    assert fake.calls == [{"Bytes": b"\x89PNG"}]
    assert out.kind == "image" and out.is_bill is True
    assert "Crocin" in " ".join(s.text for s in out.segments)


def test_image_routed_via_api(monkeypatch):
    fake = FakeTextract()
    monkeypatch.setattr(api, "load_upload", lambda key: b"img")
    monkeypatch.setattr(image, "_default_client", lambda: fake)
    out = api.read_input(req(upload_key="u/2.png", content_type="image/png"))
    assert out.kind == "image"


def test_image_client_not_created_at_import():
    assert image._client is None


def test_non_youtube_url_routed(monkeypatch):
    monkeypatch.setattr(
        url, "read_url", lambda u, client=None: url.InputText(kind="url", source_url=u, segments=[])
    )
    assert api.read_input(req(url="https://example.com")).kind == "url"


# ---------- SSRF / caps ----------
@pytest.fixture(autouse=True)
def _public_dns(monkeypatch):
    monkeypatch.setattr(url, "_resolve", lambda host: ["93.184.216.34"])


def _ok(request):
    return httpx.Response(200, text=HTML, headers={"content-type": "text/html"})


@pytest.mark.parametrize(
    "u",
    [
        "http://127.0.0.1/",
        "http://localhost:80/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/x",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://user:pw@example.com/",
        "https://example.com:8443/",
    ],
)
def test_ssrf_literal_blocked(u, monkeypatch):
    monkeypatch.setattr(url, "_resolve", lambda host: ["127.0.0.1"])  # localhost
    called = []
    out = url.read_url(u, client=client_for(lambda r: called.append(1) or _ok(r)))
    assert out.segments[0].seg_id == "error" and not called


def test_ssrf_hostname_resolving_private(monkeypatch):
    monkeypatch.setattr(url, "_resolve", lambda host: ["93.184.216.34", "10.1.2.3"])
    out = url.read_url("https://evil.example/", client=client_for(_ok))
    assert out.segments[0].seg_id == "error"


def test_ssrf_redirect_to_metadata_blocked():
    hits = []

    def h(request):
        hits.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/"})

    out = url.read_url("https://example.com/r", client=client_for(h))
    assert out.segments[0].seg_id == "error"
    assert hits == ["https://93.184.216.34/r"]


def test_redirect_public_followed_and_max_hops():
    def ok_chain(request):
        if request.url.path == "/a":
            return httpx.Response(302, headers={"location": "/b"})
        return _ok(request)

    assert url.read_url("https://example.com/a", client=client_for(ok_chain)).segments[0].seg_id != "error"
    loop = lambda r: httpx.Response(302, headers={"location": "/a"})  # noqa: E731
    assert url.read_url("https://example.com/a", client=client_for(loop)).segments[0].seg_id == "error"


def test_url_body_over_cap(monkeypatch):
    monkeypatch.setattr(url, "max_bytes", lambda: 1000)
    big = httpx.Response(200, content=b"a" * 5000, headers={"content-type": "text/html"})
    out = url.read_url("https://example.com/", client=client_for(lambda r: big))
    assert out.segments[0].seg_id == "error" and "large" in out.segments[0].text


def test_url_bad_content_type():
    r = httpx.Response(200, content=b"\x00", headers={"content-type": "image/png"})
    out = url.read_url("https://example.com/", client=client_for(lambda _: r))
    assert out.segments[0].seg_id == "error"


def test_url_pdf_body_routed_to_pdf_reader():
    data = make_pdf(["Hello from a pdf."])
    r = httpx.Response(200, content=data, headers={"content-type": "application/pdf"})
    out = url.read_url("https://example.com/f.pdf", client=client_for(lambda _: r))
    assert out.kind == "pdf" and out.segments[0].page == 1
    assert out.source_url == "https://example.com/f.pdf"


def test_pdf_byte_cap(monkeypatch):
    monkeypatch.setattr(pdf.config, "load", lambda name: {"max_upload_mb": 0})
    out = pdf.read_pdf(make_pdf(["x y."]))
    assert out.segments[0].seg_id == "error"


def test_pdf_page_cap(monkeypatch):
    monkeypatch.setattr(pdf, "MAX_PAGES", 2)
    out = pdf.read_pdf(make_pdf(["One.", "Two.", "Three."]))
    assert {s.page for s in out.segments} == {1, 2}


def test_bill_summary_lines_not_items():
    assert not text.is_bill_text("Pharmacy\nTotal 55.00\nGST 5.00")


def test_youtube_other_errors_mapped(monkeypatch):
    class Api:
        def fetch(self, vid, languages=None):
            raise RuntimeError("boom")

    monkeypatch.setattr(youtube, "YouTubeTranscriptApi", Api)
    with pytest.raises(ValueError, match="transcript_unavailable"):
        youtube.read_youtube("https://youtu.be/dQw4w9WgXcQ")


# ---------- DNS-rebinding pin ----------
def test_request_pinned_to_validated_ip_with_host_and_sni():
    seen = {}

    def h(request):
        seen["ip"] = request.url.host
        seen["host"] = request.headers["host"]
        seen["sni"] = request.extensions.get("sni_hostname")
        seen["scheme"] = request.url.scheme
        return _ok(request)

    out = url.read_url("https://example.com/a?q=1", client=client_for(h))
    assert out.segments[0].seg_id != "error"
    assert seen == {"ip": "93.184.216.34", "host": "example.com", "sni": "example.com", "scheme": "https"}


def test_ipv6_pinned_in_brackets(monkeypatch):
    monkeypatch.setattr(url, "_resolve", lambda host: ["2606:2800:220:1::1"])
    seen = {}

    def h(request):
        seen["ip"] = request.url.host
        return _ok(request)

    url.read_url("https://example.com:443/", client=client_for(h))
    assert seen["ip"] == "2606:2800:220:1::1"


def test_rebinding_second_resolution_never_used(monkeypatch):
    answers = [["93.184.216.34"], ["169.254.169.254"]]
    monkeypatch.setattr(url, "_resolve", lambda host: answers.pop(0) if len(answers) > 1 else answers[0])
    ips = []

    def h(request):
        ips.append(request.url.host)
        return _ok(request)

    out = url.read_url("https://rebind.example/", client=client_for(h))
    assert out.segments[0].seg_id != "error"
    assert ips == ["93.184.216.34"]  # connected to the validated IP, not the later answer


def test_cgnat_blocked():
    out = url.read_url("http://100.64.1.1/", client=client_for(_ok))
    assert out.segments[0].seg_id == "error"


def test_youtube_ip_block_is_transcript_unavailable(monkeypatch):
    from youtube_transcript_api import IpBlocked, RequestBlocked

    for exc in (RequestBlocked("v"), IpBlocked("v")):
        class Api:
            def fetch(self, vid, languages=None, _e=exc):
                raise _e

        monkeypatch.setattr(youtube, "YouTubeTranscriptApi", Api)
        with pytest.raises(ValueError, match="transcript_unavailable"):
            youtube.read_youtube("https://youtu.be/dQw4w9WgXcQ")


def test_youtube_not_found_stays_no_captions(monkeypatch):
    from youtube_transcript_api import NoTranscriptFound

    class Api:
        def fetch(self, vid, languages=None):
            raise NoTranscriptFound(vid, ["en"], None)

    monkeypatch.setattr(youtube, "YouTubeTranscriptApi", Api)
    with pytest.raises(ValueError, match="no_captions"):
        youtube.read_youtube("https://youtu.be/dQw4w9WgXcQ")


def test_is_bill_split_name_and_amount_lines():
    raw = "Apollo Pharmacy\nCrocin\n45.00\nDolo 650\n₹30.00\nTotal\n75.00\nGST\n3.00"
    assert text.is_bill_text(raw)
    assert not text.is_bill_text("Hello\n45.00\n30.00")
    assert not text.is_bill_text("Apollo Pharmacy\nTotal\n75.00\nGST\n3.00\nSubtotal\n72.00")


def test_youtube_blocked_falls_back_to_gemini(monkeypatch):
    from youtube_transcript_api import RequestBlocked

    from backend.ingest import youtube

    class Api:
        def fetch(self, vid, languages):
            raise RequestBlocked(vid)

    monkeypatch.setattr(youtube, "YouTubeTranscriptApi", Api)
    monkeypatch.setattr(youtube, "_gemini_transcript", lambda url: [("Hello there.", 0.0), ("Bye.", 4.5)])
    out = youtube.read_youtube("https://youtu.be/abc")
    assert [s.text for s in out.segments] == ["Hello there.", "Bye."] and out.segments[1].start_s == 4.5


def test_gemini_transcript_none_without_key(monkeypatch):
    from backend.ingest import youtube

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert youtube._gemini_transcript("https://youtu.be/abc") is None
