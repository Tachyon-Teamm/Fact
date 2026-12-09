from backend.search.bm25 import Bm25, tokenize
from backend.search.chunk import chunk


def rec(text, **kw):
    r = {"doc_id": "d", "url": "https://www.pib.gov.in/x", "title": "T", "publisher": "PIB",
         "tier": "T1", "published_at": None, "fetched_at": "2026-01-01T00:00:00Z", "text": text}
    r.update(kw)
    return r


def words(n):
    return " ".join(f"w{i}" for i in range(n))


def test_offsets_slice_exactly():
    text = "  " + words(700).replace(" w10 ", "\n\n w10 ")
    ps = chunk(rec(text))
    assert len(ps) > 1
    for p in ps:
        assert text[p.char_start:p.char_end] == p.text
        assert p.origin == "corpus" and p.domain == "pib.gov.in" and p.page is None


def test_overlap_and_ids():
    ps = chunk(rec(words(600)))
    last = ps[0].text.split()[-1]
    assert last in ps[1].text.split()
    assert len(ps[0].text.split()) == 250
    import hashlib
    assert ps[0].passage_id == hashlib.sha256(ps[0].text.encode()).hexdigest()


def test_short_doc_single_and_no_tiny_tail():
    assert len(chunk(rec("hello world"))) == 1
    assert chunk(rec("")) == []
    ps = chunk(rec(words(255)))  # tail would be fully inside previous overlap
    assert len(ps) == 2
    assert ps[-1].char_end == len(words(255))
    ps = chunk(rec(words(250)))
    assert len(ps) == 1


def test_bm25_ranking():
    others = ["Cricket scores today", "Rain forecast for Delhi", "Train timetable update", "Election dates announced"]
    ps = [chunk(rec(t))[0] for t in others]
    ps.append(chunk(rec("The scheme gives ₹5000 to women under the scheme"))[0])
    idx = Bm25(ps).top("5000 women scheme", 2)
    assert idx[0][0] == 4 and idx[0][1] > 0
    assert len(idx) == 1  # zero-score passages are excluded


def test_tokenize_keeps_devanagari_and_digits():
    assert "5000" in tokenize("₹5000,")
    assert tokenize("महिला योजना!") == ["महिला", "योजना"]
    assert tokenize("Hello, World.") == ["hello", "world"]
