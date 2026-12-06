"""R03 structural analogy: synthetic evidence, actual FHRR, no live memory."""
import pytest
from concept_structural_analogy import compare_concepts
from hyperdimensional import FHRRHyperdimensionalEngine


class MemoryFixture:
    def __init__(self, concepts, *, vsa=None, truncated=()):
        self.concepts = concepts
        self.vsa = vsa
        self.truncated = truncated

    def recall_episode_concepts(self, scope, value, *, role, limit):
        rows = [
            {"scope": scope, "unit_id": f"{value}:{i}",
             "roles": {"subject": value, "predicate": p, "object": o,
                       "polarity": n}}
            for i, (p, o, n) in enumerate(self.concepts.get(value, ()))
        ]
        truncated = value in self.truncated or len(rows) > limit
        return {"scope": scope, "role": role, "value": value,
                "status": "TRUNCATED" if truncated else ("CANDIDATES" if rows else "NO_MATCH"),
                "truncated": truncated, "candidates": rows[:limit]}


def feature(predicate, obj, polarity="positive"):
    return predicate, obj, polarity


anchors = [feature("has_function", "control-flow"), feature("has_part", "actuator")]
extra = feature("has_part", "sensor")


def test_transfer_with_real_fhrr():
    m = MemoryFixture({"valve:a": anchors, "valve:b": anchors+[extra]},
                      vsa=FHRRHyperdimensionalEngine(dimension=10000))
    r = compare_concepts(m, "s", "valve:a", "valve:b")
    assert r["status"] == "HYPOTHESES"
    assert len(r["shared"]) == 2 and len(r["hypotheses"]) == 1
    h = r["hypotheses"][0]
    assert (h["subject"], h["predicate"], h["object"]) == ("valve:a", "has_part", "sensor")
    assert h["source_units"] == ["valve:b:2"]
    assert not h["facts_verified"] and not h["execution_authorized"]
    assert not r["identity_verified"] and not r["facts_verified"]
    assert 0 < r["fhrr_similarity"] <= 1.001


def test_shared_predicate_alone_is_not_analogy():
    m = MemoryFixture({"a": anchors, "b": [feature("has_part", "wheel"),
                                             feature("has_function", "transport")]})
    r = compare_concepts(m, "s", "a", "b")
    assert r["status"] == "INSUFFICIENT_EVIDENCE"
    assert r["hypotheses"] == []


def test_repeated_evidence_is_one_anchor():
    m = MemoryFixture({"a": [anchors[0]]*3, "b": [anchors[0]]*2+[extra]})
    r = compare_concepts(m, "s", "a", "b")
    assert r["status"] == "INSUFFICIENT_EVIDENCE"
    assert len(r["shared"]) == 1


def test_conflict_abstains():
    m = MemoryFixture({"a": anchors+[feature("has_part", "sensor", "negative")],
                       "b": anchors+[extra]})
    assert compare_concepts(m, "s", "a", "b")["status"] == "CONFLICT"


def test_negative_only_not_transferred():
    m = MemoryFixture({"a": anchors, "b": anchors+[feature("has_part", "sensor", "negative")]})
    r = compare_concepts(m, "s", "a", "b")
    assert r["status"] == "NO_NEW_RELATION"
    assert r["hypotheses"] == []


def test_truncation_and_missing():
    m = MemoryFixture({"a": anchors, "b": anchors+[extra]}, truncated=("b",))
    assert compare_concepts(m, "s", "a", "b")["status"] == "TRUNCATED"
    assert compare_concepts(MemoryFixture({"a": anchors}), "s", "a", "b")["status"] == "INSUFFICIENT_EVIDENCE"


def test_context_mismatch_rejected():
    class WrongScope(MemoryFixture):
        def recall_episode_concepts(self, *args, **kwargs):
            return super().recall_episode_concepts("other", args[1], **kwargs)
    with pytest.raises(ValueError, match="RECALL_CONTEXT_MISMATCH"):
        compare_concepts(WrongScope({"a": anchors, "b": anchors}), "s", "a", "b")


@pytest.mark.parametrize("target,source,limit", [("a","a",16),("A","b",16),("a","b",32)])
def test_invalid_requests(target, source, limit):
    with pytest.raises(ValueError):
        compare_concepts(MemoryFixture({}), "s", target, source, limit=limit)


def test_bounded_output():
    m = MemoryFixture({"a": anchors, "b": anchors+[feature("has_part", str(i)) for i in range(12)]})
    r = compare_concepts(m, "s", "a", "b")
    assert r["status"] == "HYPOTHESES" and len(r["hypotheses"]) == 8
    assert r["hypotheses_truncated"]
