import pytest
from episode_reconstruction import recover_episode


class Memory:
    def __init__(self):
        self.rows = []
        self.nodes = {}
        self.truncated = set()

    def add(self, eid, subject, obj, scope="s", context="fixture"):
        self.nodes[eid] = {"node_id": eid, "session_id": scope, "context": context}
        self.rows.append({"scope": scope, "reference": "episode:"+eid,
                          "kind": "relation", "evidence": subject+" has "+obj,
                          "unit_id": str(len(self.rows)), "source_id": eid,
                          "roles": {"episode": eid, "subject": subject, "object": obj,
                                    "subject_label": "porta", "predicate": "has_part",
                                    "polarity": "positive", "modality": "visual"}})

    def recall_episode_concepts(self, scope, value, *, role, limit):
        rows = [r for r in self.rows if r["scope"] == scope
                and r["roles"].get(role, "").casefold() == value.casefold()]
        truncated = role in self.truncated or len(rows) > limit
        return {"scope": scope, "role": role, "value": value.casefold(),
                "status": "TRUNCATED" if truncated else ("CANDIDATES" if rows else "NO_MATCH"),
                "truncated": truncated, "candidates": rows[:limit]}

    def get_episodic_node(self, eid):
        return self.nodes.get(eid)


@pytest.fixture
def memory():
    m = Memory()
    m.add("ep1", "porta:fisica", "dobradica", context="moac-contours-1")
    m.add("ep1", "porta:fisica", "macaneta", context="moac-contours-1")
    m.add("ep2", "porta:rede", "endpoint")
    m.add("ep3", "porta:fisica", "dobradica", scope="other")
    return m


def test_ambiguous_label(memory):
    r = recover_episode(memory, "s", [("subject_label", "PORTA")])
    assert r["status"] == "AMBIGUOUS" and r["episode_ids"] == ["ep1", "ep2"]
    assert "semantic" not in r


def test_partial_cues_reconstruct_only_stored_proposals(memory):
    r = recover_episode(memory, "s", [("subject_label", "porta"), ("object", "dobradica")])
    assert r["status"] == "RECALLED_PROPOSALS" and r["episode_id"] == "ep1"
    assert {x["roles"]["object"] for x in r["conceptual"]} == {"dobradica", "macaneta"}
    assert {x["text"] for x in r["semantic"]} == {"porta:fisica has dobradica", "porta:fisica has macaneta"}
    assert r["visual"]["status"] == "CODEC_REFERENCE_ONLY"
    assert r["audio"]["status"] == "NOT_RECONSTRUCTED"
    assert not r["facts_verified"] and not r["execution_authorized"]


def test_no_match_and_scope(memory):
    assert recover_episode(memory, "s", [("object", "unknown")])["status"] == "NO_MATCH"
    assert recover_episode(memory, "other", [("object", "dobradica")])["episode_id"] == "ep3"


@pytest.mark.parametrize("role", ["object", "episode"])
def test_truncated_search_abstains(memory, role):
    memory.truncated.add(role)
    assert recover_episode(memory, "s", [("object", "dobradica")])["status"] == "SEARCH_INCOMPLETE"


def test_removed_episode(memory):
    del memory.nodes["ep1"]
    with pytest.raises(ValueError, match="EPISODE_UNAVAILABLE"):
        recover_episode(memory, "s", [("object", "dobradica")])


def test_evidence_mismatch(memory):
    memory.rows[0]["reference"] = "episode:ep2"
    with pytest.raises(ValueError, match="EVIDENCE_MISMATCH"):
        recover_episode(memory, "s", [("object", "dobradica")])


@pytest.mark.parametrize("cues", [[], [("predicate", "has_part")], [("object", "")], ["object"]])
def test_invalid_cues(memory, cues):
    with pytest.raises(ValueError):
        recover_episode(memory, "s", cues)
