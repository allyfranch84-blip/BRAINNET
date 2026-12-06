"""R01 integration tests: real temporary SQLite, no live memory or LLM.

Run from repository root: PYTHONPATH=BRAIN python -m pytest -q benchmarks/memory/test_shared_concept_recall.py
"""
import sqlite3

import pytest

from hmem_engine import HMemEngine
from moac_conceptual_memory import ConceptualIndex


@pytest.fixture
def memory(tmp_path):
    # No vector computation is required for this read-only bridge.
    engine = HMemEngine(None, db_path=str(tmp_path / "hmem_test.db"))
    try:
        yield engine
    finally:
        engine._conn.close()


def add(index, scope, reference, *, subject="hinge", kind="document", obj="door"):
    text = subject + " connects " + obj
    return index.ingest(
        scope, kind=kind, reference=reference, label=reference, text=text,
        proposals=[{"kind": "relation", "roles": {
            "subject": subject, "predicate": "connects", "object": obj},
            "gloss": "", "start": 0, "end": len(text)}])


def dump(path):
    with sqlite3.connect(path) as con:
        return tuple(con.iterdump())


def test_transfer_between_independent_consumers(memory):
    writer = memory.conceptual_index
    add(writer, "session_A", "host-visual-observation")
    add(writer, "session_A", "host-code-observation", kind="code", obj="panel")
    add(writer, "session_B", "different-session")
    before = dump(memory.db_path)
    first = memory.recall_concept("session_A", " HINGE ", role="subject")
    # Another consumer opens the same database, not a second knowledge store.
    second = ConceptualIndex(memory.db_path, read_only=True).recall_evidenced(
        "session_A", "hinge", role="subject")
    assert first == second
    assert first["status"] == "CANDIDATES"
    assert len(first["candidates"]) == 2
    assert {r["reference"] for r in first["candidates"]} == {
        "host-visual-observation", "host-code-observation"}
    assert {r["evidence"] for r in first["candidates"]} == {
        "hinge connects door", "hinge connects panel"}
    assert len({r["unit_id"] for r in first["candidates"]}) == 2
    assert not first["identity_verified"]
    for row in first["candidates"]:
        assert not row["facts_verified"] and not row["execution_authorized"]
        assert row["scope"] == "session_A"
    assert dump(memory.db_path) == before


def test_exact_roles_and_source_filter(memory):
    add(memory.conceptual_index, "s", "doc")
    assert memory.recall_concept("s", "door", role="subject")["status"] == "NO_MATCH"
    assert memory.recall_concept("s", "door", role="object")["status"] == "CANDIDATES"
    assert memory.recall_concept("s", "hinge", role="subject", source_kind="code")["status"] == "NO_MATCH"


def test_saturation_is_visible(memory):
    for n in range(3):
        add(memory.conceptual_index, "s", "doc" + str(n))
    r = memory.recall_concept("s", "hinge", role="subject", limit=2)
    assert r["status"] == "TRUNCATED" and r["truncated"]
    assert len(r["candidates"]) == 2


def test_corrupt_evidence_is_not_recalled(memory):
    add(memory.conceptual_index, "s", "doc")
    with sqlite3.connect(memory.db_path) as con:
        con.execute("UPDATE hmem_concept_sources SET compressed = ?", (b"invalid",))
    with pytest.raises(ValueError, match="SOURCE_CORRUPT"):
        memory.recall_concept("s", "hinge", role="subject")


def test_writable_index_rejected(memory):
    with pytest.raises(ValueError, match="READ_ONLY_REQUIRED"):
        memory.conceptual_index.recall_evidenced("s", "hinge", role="subject")


def test_no_initialization_on_missing_index(memory):
    before = dump(memory.db_path)
    with pytest.raises(sqlite3.OperationalError, match="no such table"):
        memory.recall_concept("s", "hinge", role="subject")
    assert dump(memory.db_path) == before
