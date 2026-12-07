import json
from types import SimpleNamespace

import pytest
from cognitive_long_reading import eligible, passages, parse, read_message, CHUNK_BYTES


def response(text, finish="stop"):
    return SimpleNamespace(text=text, model="fixture", finish_reason=finish)


def fixture_infer(stage, prompt, schema, model):
    if stage == "cog01_synthesis":
        assert model == "fixture"
        return response("Síntese de teste [E1].")
    data = json.loads(prompt.split("\n", 1)[1])
    text = data["passage"]
    marker = text[:32]
    return response(json.dumps({"items": [{"kind": "evidence", "quote": marker, "note": "Trecho observado"}]}))


def document():
    return "".join("linha %04d: %s\n" % (i, "á" * 20 + "x" * 31) for i in range(480))


def test_unicode_source_coverage():
    text = document()
    assert 30000 <= len(text) <= 32000
    parts = passages(text)
    assert "".join(p.text for p in parts) == text
    assert all(text[p.start:p.end] == p.text and len(p.text.encode("utf-8")) <= CHUNK_BYTES for p in parts)
    assert all(a.end == b.start for a, b in zip(parts, parts[1:]))


def test_normal_chat_eligibility():
    assert eligible("x" * 1801)
    assert not eligible("x" * 1800)
    assert not eligible("/copy " + "x" * 3000)


def test_anchor_is_literal_and_unique():
    part = passages("abc abc único")[0]
    for bad in ("absent", "abc"):
        with pytest.raises(ValueError):
            parse(json.dumps({"items": [{"kind": "example", "quote": bad, "note": "note"}]}), part)
    rows = parse(json.dumps({"items": [{"kind": "example", "quote": "único", "note": "note"}]}), part)
    assert rows[0]["start"] == 8


def test_full_read_and_progress():
    text = document()
    ticks = []
    def infer(stage, prompt, schema, model):
        if stage == "cog01_synthesis":
            return response("Síntese de teste [E1].")
        body = json.loads(prompt.split("\n", 1)[1])["passage"]
        # Unique numbered line within each segment.
        start = body.index("linha")
        quote = body[start:start+11]
        return response(json.dumps({"items": [{"kind": "evidence", "quote": quote, "note": "Observação"}]}))
    result = read_message(text, infer, lambda: None, lambda a,b: ticks.append((a,b)))
    assert result["status"] == "CONVERSATION"
    assert result["dispatched"] is False
    meta = result["cog01"]
    assert meta["semantic_coverage"] == "UNVERIFIED"
    assert len(meta["records"]) == len(passages(text))
    assert ticks[-1] == (len(passages(text)), len(passages(text)))
    for r in meta["records"]:
        assert text[r["start"]:r["end"]] == r["quote"]


def test_invalid_extraction_never_synthesizes():
    calls = []
    def infer(stage, prompt, schema, model):
        calls.append(stage)
        return response('{"items":[{"kind":"evidence","quote":"invented","note":"x"}]}')
    result = read_message("a" * 6000, infer, lambda: None)
    assert result["status"] == "INCOMPLETE"
    assert result["cog01"]["failed"] == [1, 2]
    assert calls == ["cog01_extract", "cog01_extract"]


def test_backend_failure_and_oversize():
    def infer(*args):
        raise RuntimeError("private backend detail")
    result = read_message("a" * 9000, infer, lambda: None)
    assert result["status"] == "INCOMPLETE"
    assert result["cog01"]["attempted"] == 1
    assert "private backend detail" not in result["reply"]
    result = read_message("a" * 32001, infer, lambda: None)
    assert result["status"] == "INCOMPLETE" and not result["dispatched"]


def test_cancel_propagates():
    def cancel():
        raise RuntimeError("cancelled")
    with pytest.raises(RuntimeError, match="cancelled"):
        read_message("a" * 3000, fixture_infer, cancel)
