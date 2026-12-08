import pytest
import numpy as np
from semantic_vehicle_retrieval import compare, cosine_scores
from test_semantic_vehicle_expansion import fixture


def test_lexical_only_not_neural():
    r = compare(fixture(), top_k=1)
    assert r["status"] == "ENCODER_NOT_REQUESTED"
    assert r["neural"] is None
    assert r["lexical"]["selected_ids"] == [1]
    assert r["lexical"]["recall"] == .5
    assert not r["facts_verified"] and not r["action_authorized"]


def test_encoder_candidate_order_and_existing_realizer():
    calls = []
    def encode(q, docs):
        calls.append((q, docs))
        assert len(docs) == 3
        return [[1,0], [.8,.2], [-1,0], [1,0]]
    r = compare(fixture(), top_k=2, encode=encode, encoder_id="controlled")
    assert len(calls) == 1
    assert r["status"] == "COMPARISON_AVAILABLE"
    assert r["neural"]["selected_ids"] == [3,1]
    assert r["neural"]["precision"] == r["neural"]["recall"] == 1
    assert "O grafite é" in r["neural"]["text"]
    assert "A mesa é" not in r["neural"]["text"]
    assert r["neural"]["evidence_refs"] == ["fixture:3","fixture:1"]
    assert not r["quality_verified"] and not r["automatic_promotion"]


@pytest.mark.parametrize("vectors", [
    [[1,0],[1,0]], [[0,0],[1,0],[1,0],[1,0]],
    [[1,0],[1,0],[1,np.nan],[1,0]],
])
def test_bad_embeddings_distinct_from_fallback(vectors):
    r = compare(fixture(), top_k=1, encode=lambda *_: vectors)
    assert r["status"] == "ENCODER_UNAVAILABLE"
    assert r["neural"] is None
    assert r["lexical"]["selected_ids"] == [1]


def test_oracle_never_used_to_rank_or_choose_k():
    case = fixture()
    encode = lambda *_: [[1,0],[1,0],[0,1],[0,1]]
    a = compare(case, top_k=2, encode=encode)
    case["required_ids"] = [2]
    b = compare(case, top_k=2, encode=encode)
    assert a["neural"]["selected_ids"] == b["neural"]["selected_ids"] == [1,2]
    assert a["neural"]["recall"] != b["neural"]["recall"]


def test_cosine_is_scale_invariant():
    assert cosine_scores([[2,0],[20,0],[-1,0]],2) == [1.,-1.]


def test_invalid_k():
    with pytest.raises(ValueError, match="INVALID_TOP_K"):
        compare(fixture(), top_k=4)


def test_classical_controls_are_opt_in_and_keep_existing_rank():
    a = compare(fixture(), top_k=2)
    b = compare(fixture(), top_k=2, classical_controls=True)
    assert a["classical_controls"] is None
    assert a["lexical"]["selected_ids"] == b["lexical"]["selected_ids"]
    assert b["neural"] is None and b["status"] == "ENCODER_NOT_REQUESTED"
    assert b["classical_controls"]["joint_scoring_seconds"] >= 0
    for name in ("bm25", "trigram_cosine"):
        assert b["classical_controls"][name]["structural_verified"]
    assert not b["action_authorized"] and not b["facts_verified"]


def test_classical_controls_handle_empty_and_short_terms():
    from semantic_vehicle_retrieval import classical_control_scores
    assert classical_control_scores("a", []) == {"bm25": [], "trigram_cosine": []}
    r = classical_control_scores("a", ["a", "b", ""])
    assert r["bm25"][0] > 0
    assert r["bm25"][1:] == [0, 0]
    assert r["trigram_cosine"] == [0, 0, 0]


@pytest.mark.parametrize("index", range(12))
def test_r01_classical_controls_match_frozen_diagnostic(index):
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "docs" / "fixtures"
    cases = json.loads((root / "R01_S01_SOURCE_PILOT.json").read_text(encoding="utf-8"))["cases"]
    audit = json.loads((root / "R01_S01_RETRIEVAL_CONTROL_AUDIT.json").read_text(encoding="utf-8"))
    row = cases[index]
    expected = {r["id"]: r for r in audit["perCase"]}[row["id"]]["results"]
    for k in (1, 2, 3):
        result = compare(row["case"], top_k=k, classical_controls=True)
        for name in ("bm25", "trigram_cosine"):
            actual = result["classical_controls"][name]
            scores = {x["id"]: x["score"] for x in expected[name]["ranked"]}
            assert {x["id"]: x["score"] for x in actual["ranked"]} == pytest.approx(scores)
            assert actual["selected_ids"] == [x["id"] for x in expected[name]["ranked"][:k]]
            metric = expected[name]["metrics"][k-1]
            assert actual["precision"] == pytest.approx(metric["precision"])
            assert actual["recall"] == pytest.approx(metric["recall"])
            assert actual["structural_verified"]
        assert result["neural"] is None and not result["automatic_promotion"]
