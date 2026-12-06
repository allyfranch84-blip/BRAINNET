"""R02: explicit episode/contextual-ID linkage using the existing SQLite."""
import sqlite3
import pytest
from hmem_engine import HMemEngine
from abstract_understanding import Observation, Proposal, Relation


@pytest.fixture
def memory(tmp_path):
    engine = HMemEngine(None, db_path=str(tmp_path / "hmem_test.db"))
    try:
        # Create episodes without vector operations; this test targets the index.
        for i, scope in enumerate(("session_A", "session_A", "session_B")):
            engine._conn.execute(
                "INSERT INTO hmem_nodes (node_id,timestamp,year,month,day,session_id,"
                "step_idx,concept_label,payload_json,context_tuple) VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("ep"+str(i), 1.0, 2026, 12, 6, scope, i, "porta", "{}", "fixture"))
        yield engine
    finally:
        engine._conn.close()


def proposal(subject="porta:fisica", scope="session_A", modality="visual", negative=False):
    return Proposal(Relation(subject, "has_part", "dobradica" if subject=="porta:fisica"
                             else "endpoint", scope, negative),
                    Observation(modality, "fixture:"+modality))


def admit(memory, episode="ep0", p=None):
    return memory.index_episode_proposal(
        episode, p or proposal(), excerpt="host supplied evidence",
        subject_label="porta", object_label="componente")


def test_distinct_senses_and_cross_modal_reuse(memory):
    first = admit(memory)
    assert admit(memory)["added"] == 0
    admit(memory, "ep1", proposal(modality="text"))
    admit(memory, "ep1", proposal("porta:rede", modality="structural"))
    rows = memory.recall_episode_concepts("session_A", "PORTA", role="subject_label")
    assert rows["status"] == "CANDIDATES"
    assert {x["roles"]["subject"] for x in rows["candidates"]} == {"porta:fisica","porta:rede"}
    physical = memory.recall_episode_concepts("session_A","porta:fisica",role="subject")
    assert {x["roles"]["modality"] for x in physical["candidates"]} == {"visual","text"}
    assert any(x["source_id"] == first["source_id"] for x in physical["candidates"])
    assert all(not x["facts_verified"] and not x["execution_authorized"]
               and not x["identity_verified"] for x in rows["candidates"])
    assert memory.recall_episode_concepts("session_B","porta",role="subject_label")["status"]=="NO_MATCH"


def test_wrong_scope_and_absent_episode(memory):
    for episode in ("ep2","missing"):
        with pytest.raises(ValueError, match="EPISODE_UNAVAILABLE"):
            admit(memory, episode)


def test_negative_polarity_and_dangling_link(memory):
    admit(memory, p=proposal(negative=True))
    row = memory.recall_episode_concepts("session_A","ep0",role="episode")["candidates"][0]
    assert row["roles"]["polarity"] == "negative"
    memory._conn.execute("DELETE FROM hmem_nodes WHERE node_id='ep0'")
    with pytest.raises(ValueError, match="EPISODE_UNAVAILABLE"):
        memory.recall_episode_concepts("session_A","porta",role="subject_label")


def test_read_is_nonmutating_and_reopens(memory):
    admit(memory)
    with sqlite3.connect(memory.db_path) as con:
        before = tuple(con.iterdump())
    other = HMemEngine(None, db_path=memory.db_path)
    try:
        assert other.recall_episode_concepts("session_A","porta",role="subject_label")["status"]=="CANDIDATES"
        with sqlite3.connect(memory.db_path) as con:
            assert tuple(con.iterdump()) == before
    finally:
        other._conn.close()


def test_untrusted_shapes_rejected(memory):
    with pytest.raises(ValueError, match="INVALID_PROPOSAL"):
        admit(memory, p={"subject":"porta"})
    with pytest.raises(ValueError, match="CONTEXTUAL_ID_NOT_NORMALIZED"):
        admit(memory, p=proposal("PORTA:FISICA"))
    with pytest.raises(ValueError, match="PRIVATE_EPISODE_SCOPE_REQUIRED"):
        admit(memory, p=proposal(scope="semantic-public"))
    with pytest.raises(ValueError, match="INVALID_EPISODE_ROLE"):
        memory.recall_episode_concepts("session_A","porta",role="predicate")
