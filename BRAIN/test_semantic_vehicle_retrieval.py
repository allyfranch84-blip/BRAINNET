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


def test_negative_case_requires_explicit_mode_and_legacy_still_forces_candidates():
    case = fixture()
    case["required_ids"] = []
    with pytest.raises(ValueError, match="INVALID_ORACLE"):
        compare(case, top_k=1)
    r = compare(case, top_k=1, allow_unanswerable=True)
    assert not r["oracle_has_relevant_blocks"]
    assert r["lexical"]["selected_ids"]
    assert r["lexical"]["precision"] == 0
    assert r["lexical"]["recall"] is None
    assert r["selective"] is None


def test_selective_negative_abstention_does_not_realize_empty_plan():
    case = fixture()
    case["question"] = "zzzz"
    case["required_ids"] = []
    r = compare(case, top_k=1, allow_unanswerable=True,
                selective_floors={"lexical": .01})
    arm = r["selective"]["lexical"]
    assert arm["status"] == "ABSTAIN_BELOW_FLOOR"
    assert arm["selected_ids"] == [] and arm["text"] is None
    assert arm["false_accept"] is False and arm["exact_selection"]
    assert arm["recall"] is None and arm["precision"] is None
    assert not arm["structural_verified"] and not arm["calibration_verified"]


def test_selective_reports_false_accept_and_missed_required_without_using_oracle():
    case = fixture()
    a = compare(case, top_k=1, selective_floors={"lexical": .01})
    case["required_ids"] = []
    b = compare(case, top_k=1, allow_unanswerable=True,
                selective_floors={"lexical": .01})
    x, y = a["selective"]["lexical"], b["selective"]["lexical"]
    assert x["selected_ids"] == y["selected_ids"] == [1]
    assert x["missed_required"] == 1 and x["false_accept"] is None
    assert y["false_accept"] is True and not y["exact_selection"]


def test_selective_boundary_tie_abstains_instead_of_using_id_order():
    r = compare(fixture(), top_k=1,
                encode=lambda *_: [[1,0],[1,0],[1,0],[-1,0]],
                selective_floors={"neural": .5})
    assert r["neural"]["selected_ids"] == [1]
    arm = r["selective"]["neural"]
    assert arm["status"] == "ABSTAIN_BOUNDARY_TIE"
    assert arm["selected_ids"] == [] and arm["missed_required"] == 2
    assert arm["recall"] == 0 and not arm["exact_selection"]


def test_selective_unavailable_encoder_is_not_abstention_or_success():
    r = compare(fixture(), top_k=1, encode=lambda *_: [[0,0]],
                selective_floors={"neural": .5})
    assert r["status"] == "ENCODER_UNAVAILABLE"
    arm = r["selective"]["neural"]
    assert arm["status"] == "METHOD_UNAVAILABLE"
    assert arm["selected_ids"] is None and arm["exact_selection"] is None


@pytest.mark.parametrize("floors", [{}, {"unknown": .1}, {"neural": .1},
                                      {"lexical": True}, {"lexical": float("nan")},
                                      {"bm25": .1}])
def test_selective_rejects_invalid_or_unavailable_method_configuration(floors):
    with pytest.raises(ValueError, match="INVALID_SELECTIVE_FLOORS"):
        compare(fixture(), top_k=1, selective_floors=floors)


def test_selective_all_controls_are_experimental_and_preserve_fixed_k():
    case = fixture()
    kwargs = {"top_k": 2, "classical_controls": True}
    a = compare(case, **kwargs)
    b = compare(case, **kwargs, selective_floors={"lexical": .01, "bm25": .01,
                                                 "trigram_cosine": .01})
    assert a["lexical"]["selected_ids"] == b["lexical"]["selected_ids"]
    for name in ("bm25", "trigram_cosine"):
        assert a["classical_controls"][name]["selected_ids"] == b["classical_controls"][name]["selected_ids"]
    assert all(not x["calibration_verified"] and not x["action_authorized"]
               for x in b["selective"].values())


@pytest.mark.parametrize("index", range(16))
def test_r01_new_source_selective_fixture_preflight(index):
    import json
    from pathlib import Path
    from semantic_vehicle_expansion import prepare_case
    path = Path(__file__).resolve().parents[1] / "docs" / "fixtures" / "R01_SELECTIVE_SOURCE_PILOT.json"
    rows = json.loads(path.read_text(encoding="utf-8"))["cases"]
    assert len(rows) == len({r["id"] for r in rows}) == 16
    validation = {r["source_group"] for r in rows if r["split"] == "validation"}
    test = {r["source_group"] for r in rows if r["split"] == "test"}
    assert len(validation) == len(test) == 2 and not validation & test
    row = rows[index]
    _, blocks, required = prepare_case(row["case"], allow_empty_required=True)
    assert len(blocks) == 4
    r = compare(row["case"], top_k=2, classical_controls=True, allow_unanswerable=True)
    assert r["oracle_has_relevant_blocks"] == bool(required)
    assert r["selective"] is None and r["neural"] is None
    assert r["lexical"]["structural_verified"]
    assert (r["lexical"]["recall"] is None) == (not required)
    assert not r["automatic_promotion"] and not r["action_authorized"]


def _selective_calibration_fixture():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "docs" / "fixtures"
    return json.loads((root / "R01_SELECTIVE_SOURCE_PILOT.json").read_text(encoding="utf-8"))["cases"]


def test_selective_calibration_reports_held_out_negative_and_positive_metrics():
    from semantic_vehicle_retrieval import calibrate_classical_pilot
    r = calibrate_classical_pilot(_selective_calibration_fixture())
    assert r["fit_split"] == "validation" and r["evaluation_split"] == "test"
    assert not r["automatic_promotion"] and not r["calibration_generalizes"]
    for m in r["methods"].values():
        assert m["validation_candidate_count"] > 1
        for split in ("validation", "test"):
            a = m[split]
            assert a["cases"] == 8 and a["positive_count"] == a["negative_count"] == 4
            assert 0 <= a["negative_false_accepts"] <= 4
            assert 0 <= a["positive_abstentions"] <= 4
            assert a["exact"] == a["positive_exact"] + 4 - a["negative_false_accepts"]
            assert a["coverage"] == a["accepted"] / 8
            assert m["fixed_k_" + split]["negative_false_accepts"] == 4


def test_held_out_labels_cannot_change_calibrated_floors():
    from semantic_vehicle_retrieval import calibrate_classical_pilot
    rows = _selective_calibration_fixture()
    a = calibrate_classical_pilot(rows)
    for row in rows:
        if row["split"] == "test":
            row["case"]["required_ids"] = [] if row["case"]["required_ids"] else [4]
    b = calibrate_classical_pilot(rows)
    for name in a["methods"]:
        assert a["methods"][name]["floor"] == b["methods"][name]["floor"]
        assert a["methods"][name]["validation"] == b["methods"][name]["validation"]


def test_calibration_rejects_source_group_leakage():
    from semantic_vehicle_retrieval import calibrate_classical_pilot
    rows = _selective_calibration_fixture()
    rows[-1]["source_group"] = rows[0]["source_group"]
    with pytest.raises(ValueError, match="CALIBRATION_SPLIT_OVERLAP"):
        calibrate_classical_pilot(rows)


def test_calibration_requires_negatives_in_each_partition():
    from semantic_vehicle_retrieval import calibrate_classical_pilot
    rows = [r for r in _selective_calibration_fixture()
            if r["split"] != "test" or r["case"]["required_ids"]]
    with pytest.raises(ValueError, match="POSITIVE_AND_NEGATIVE_CASES_REQUIRED"):
        calibrate_classical_pilot(rows)


def test_encoder_calibration_preserves_classical_and_scores_once_in_split_order():
    from semantic_vehicle_retrieval import calibrate_retrieval_pilot
    rows = _selective_calibration_fixture()
    calls = []
    def encode(question, descriptions):
        calls.append(question)
        return [[1.,0.]] + [[1.,float(i+1)] for i in range(len(descriptions))]
    expected = calibrate_classical_pilot_for_test(rows)
    result = calibrate_retrieval_pilot(rows, encode=encode, encoder_id="synthetic")
    assert calls == [r["case"]["question"] for split in ("validation","test")
                     for r in rows if r["split"] == split]
    assert result["encoder_id"] == "synthetic"
    assert result["methods"]["neural"]["test"]["cases"] == 8
    for method in expected["methods"]:
        assert result["methods"][method] == expected["methods"][method]
    assert not result["calibration_generalizes"] and not result["automatic_promotion"]


def calibrate_classical_pilot_for_test(rows):
    from semantic_vehicle_retrieval import calibrate_classical_pilot
    return calibrate_classical_pilot(rows)


def test_encoder_calibration_does_not_convert_failure_to_abstention():
    from semantic_vehicle_retrieval import calibrate_retrieval_pilot
    with pytest.raises(ValueError, match="CALIBRATION_ENCODER_UNAVAILABLE"):
        calibrate_retrieval_pilot(_selective_calibration_fixture(),
                                  encode=lambda *_: [[0.,0.]], encoder_id="broken")


def test_encoder_calibration_requires_explicit_identity():
    from semantic_vehicle_retrieval import calibrate_retrieval_pilot
    with pytest.raises(ValueError, match="INVALID_CALIBRATION_ENCODER"):
        calibrate_retrieval_pilot(_selective_calibration_fixture(), encode=lambda *_: [])


def test_calibration_reports_true_reject_all_control_without_extra_encoder_calls():
    from semantic_vehicle_retrieval import calibrate_retrieval_pilot
    rows = _selective_calibration_fixture()
    calls = []
    def encode(question, descriptions):
        calls.append(question)
        return [[1.,0.]] + [[1.,float(i+1)] for i in range(len(descriptions))]
    r = calibrate_retrieval_pilot(rows, encode=encode, encoder_id="synthetic")
    assert len(calls) == len(rows)
    for split in ("validation", "test"):
        control = r["reject_all_control"][split]
        assert control["exact"] == control["negative_count"] == 4
        assert control["positive_abstentions"] == control["positive_count"] == 4
        assert control["accepted"] == control["tp"] == control["fp"] == 0
        assert control["fn"] == 6
        assert control["coverage"] == 0 and control["negative_false_accepts"] == 0
        assert all(x["status"] == "REJECT_ALL_CONTROL" and not x["selected_ids"]
                   for x in control["details"])
        for m in r["methods"].values():
            assert m[split + "_exact_delta_vs_reject_all"] == m[split]["exact"] - control["exact"]


def test_reject_all_control_does_not_change_classical_floor():
    from semantic_vehicle_retrieval import calibrate_classical_pilot
    rows = _selective_calibration_fixture()
    result = calibrate_classical_pilot(rows)
    # These floors and exact counts were already measured by CI 47973474195.
    for method, floor, exact in (("lexical", .2, 2),
                                 ("bm25", 2.2749915566404195, 3),
                                 ("trigram_cosine", .31980107453341566, 4)):
        assert result["methods"][method]["floor"] == pytest.approx(floor)
        assert result["methods"][method]["test"]["exact"] == exact
        assert result["methods"][method]["test_exact_delta_vs_reject_all"] == exact - 4


def test_claim_unit_comparison_matches_block_budget_and_hides_oracle():
    from semantic_vehicle_retrieval import compare_proposition_units
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    case = _claim_subset_fixture()
    a = compare_proposition_units(case, top_k=1,
        objectives=[{"id":"a","claims":[[1,0],[3,0]]}])
    case["required_ids"] = [2]
    b = compare_proposition_units(case, top_k=1,
        objectives=[{"id":"different","claims":[[2,0]]}])
    for name, arm in a["methods"].items():
        other = b["methods"][name]
        assert arm["matched_claim_budget"] == arm["block"]["audit"]["emitted_claims"]
        assert len(arm["claim"]["proposed_claims"]) == arm["matched_claim_budget"]
        assert arm["claim"]["proposed_claims"] == other["claim"]["proposed_claims"]
        assert arm["block"]["selected_ids"] == other["block"]["selected_ids"]
        if arm["claim"]["status"] == "REALIZED":
            assert arm["claim"]["audit"]["emitted_claims"] == arm["matched_claim_budget"]
    assert not a["oracle_used_for_ranking"] and not a["quality_verified"]


def test_claim_unit_comparison_preserves_context_failure(monkeypatch):
    import semantic_vehicle_retrieval as module
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    case = _claim_subset_fixture()
    # Block 2 or 3 supplies a single-claim budget. Rank the connected
    # claim 1:2 first without its predecessor in the claim arm.
    def scores(question, descriptions):
        return [0.,1.,0.] if len(descriptions)==3 else [0.,0.,1.,0.,0.]
    monkeypatch.setattr(module, "lexical_scores", scores)
    r = module.compare_proposition_units(case, top_k=1,
        objectives=[{"id":"a","claims":[[1,0],[3,0]]}])
    arm = r["methods"]["lexical"]["claim"]
    assert arm["status"] == "PROPOSITION_CONTEXT_REQUIRED"
    assert arm["proposed_claims"] == [[1,2]]
    assert arm["realization"] is None and arm["audit"] is None


@pytest.mark.parametrize("index", range(12))
def test_claim_unit_comparison_on_frozen_source_pilot(index):
    import json
    from pathlib import Path
    from semantic_vehicle_retrieval import compare_proposition_units
    root = Path(__file__).resolve().parents[1] / "docs" / "fixtures"
    row = json.loads((root/"R01_S01_SOURCE_PILOT.json").read_text(encoding="utf-8"))["cases"][index]
    labels = json.loads((root/"R01_PROPOSITION_ORACLE.json").read_text(encoding="utf-8"))["cases"]
    oracle = {r["id"]:r for r in labels}[row["id"]]
    r = compare_proposition_units(row["case"], top_k=2,
        objectives=oracle["objectives"], optional_claims=oracle["optional_claims"])
    for arm in r["methods"].values():
        assert arm["claim"]["status"] == "REALIZED"
        assert arm["block"]["audit"]["emitted_claims"] == arm["claim"]["audit"]["emitted_claims"]
        assert arm["claim"]["realization"]["structural_verified"]
        assert not arm["claim"]["audit"]["facts_verified"]
    assert not r["timing_comparable_end_to_end"] and not r["automatic_promotion"]


def test_mixed_proposition_pilot_reports_every_case_and_keeps_failures():
    from lab_r01_proposition_units import run
    r = run()
    assert len(r["rows"]) == 24 and r["synthetic"] and not r["calibrated_abstention"]
    for k, methods in r["summary"].items():
        for name, arms in methods.items():
            for unit, m in arms.items():
                assert m["cases"] == 12
                assert m["positive_cases"] == 9 and m["negative_cases"] == 3
                assert m["required"] == 15
                assert 0 <= m["covered"] <= m["required"]
                assert 0 <= m["outside"] <= m["emitted"]
                assert 0 <= m["negative_false_accepts"] <= 3
                assert m["acceptable_complete"] <= m["positive_complete"] <= 9
            assert arms["block"]["blocked"] == 0
            assert arms["block"]["negative_false_accepts"] == 3
            assert arms["claim"]["blocked"] == sum(
                row["methods"][name]["claim"] is None for row in r["rows"] if row["k"] == int(k))
    assert not r["facts_verified"] and not r["automatic_promotion"]


@pytest.mark.parametrize("index", range(12))
def test_mixed_proposition_pilot_has_valid_explicit_annotations(index):
    import json
    from pathlib import Path
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    path = Path(__file__).resolve().parents[1] / "docs/fixtures/R01_PROPOSITION_MIXED_SYNTHETIC.json"
    row = json.loads(path.read_text(encoding="utf-8"))["cases"][index]
    required = sorted({tuple(ref) for obj in row["objectives"] for ref in obj["claims"]})
    result = evaluate_proposition_coverage(row["case"], selected_claims=[list(ref) for ref in required],
        objectives=row["objectives"], optional_claims=row["optional_claims"])
    assert result["acceptable_complete_selection"] and result["exact_required_selection"]
    assert result["structural_verified"] == bool(required)
    assert not result["facts_verified"]


def test_selective_claim_context_counts_predecessor_and_preserves_fixed_arm(monkeypatch):
    import semantic_vehicle_retrieval as module
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    case = _claim_subset_fixture()
    monkeypatch.setattr(module, "lexical_scores",
        lambda q, d: [1.,0.,0.] if len(d)==3 else [0.,0.,1.,0.,0.])
    opts = dict(top_k=1, objectives=[{"id":"a","claims":[[1,0],[3,0]]}])
    fixed = module.compare_proposition_units(case, **opts)["methods"]["lexical"]
    r = module.compare_proposition_units(case, selective_claim_floors={"lexical":.01}, **opts)
    arm = r["methods"]["lexical"]
    chosen = arm["selective_claim"]
    assert arm["claim"] == fixed["claim"] and arm["block"] == fixed["block"]
    assert chosen["selected_claims"] == [[1,1],[1,2]]
    assert chosen["ranked_root_claims"] == [[1,2]]
    assert chosen["context_only_claims"] == [[1,1]]
    assert chosen["unused_budget"] == 1
    assert chosen["realization"]["structural_verified"]
    assert not chosen["calibration_verified"] and not chosen["action_authorized"]


def test_selective_claim_context_refuses_dependency_over_budget(monkeypatch):
    import semantic_vehicle_retrieval as module
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    monkeypatch.setattr(module, "lexical_scores",
        lambda q, d: [0.,1.,0.] if len(d)==3 else [0.,0.,1.,.5,0.])
    r = module.compare_proposition_units(_claim_subset_fixture(), top_k=1,
        objectives=[{"id":"a","claims":[[1,0],[3,0]]}], selective_claim_floors={"lexical":.01})
    chosen = r["methods"]["lexical"]["selective_claim"]
    assert chosen["status"] == "ABSTAIN_BUDGET_OR_TIE"
    assert chosen["selected_claims"] == []
    assert chosen["realization"]["text"] is None
    assert chosen["audit"]["covered_required"] == 0


def test_selective_claim_context_transitive_closure(monkeypatch):
    import semantic_vehicle_retrieval as module
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    case = _claim_subset_fixture()
    case["blocks"][0]["plan"]["sections"][0]["claims"][1]["connector"] = "addition"
    monkeypatch.setattr(module, "lexical_scores",
        lambda q, d: [1.,0.,0.] if len(d)==3 else [0.,0.,1.,0.,0.])
    r = module.compare_proposition_units(case, top_k=1,
        objectives=[{"id":"a","claims":[[1,0],[3,0]]}], selective_claim_floors={"lexical":.01})
    chosen = r["methods"]["lexical"]["selective_claim"]
    assert chosen["selected_claims"] == [[1,0],[1,1],[1,2]]
    assert chosen["context_only_claims"] == [[1,0],[1,1]]
    assert chosen["unused_budget"] == 0


def test_selective_claim_context_boundary_tie_not_resolved_by_id(monkeypatch):
    import semantic_vehicle_retrieval as module
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    monkeypatch.setattr(module, "lexical_scores",
        lambda q, d: [0.,1.,0.] if len(d)==3 else [0.,0.,0.,1.,1.])
    r = module.compare_proposition_units(_claim_subset_fixture(), top_k=1,
        objectives=[{"id":"a","claims":[[1,0],[3,0]]}], selective_claim_floors={"lexical":.01})
    chosen = r["methods"]["lexical"]["selective_claim"]
    assert chosen["status"] == "ABSTAIN_BUDGET_OR_TIE"
    assert not chosen["selected_claims"]


def test_selective_claim_floor_is_not_oracle(monkeypatch):
    import semantic_vehicle_retrieval as module
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    case = _claim_subset_fixture()
    monkeypatch.setattr(module, "lexical_scores",
        lambda q, d: [1.,0.,0.] if len(d)==3 else [1.,0.,0.,0.,0.])
    kw = dict(top_k=1, selective_claim_floors={"lexical":.01})
    a = module.compare_proposition_units(case, objectives=[{"id":"a","claims":[[1,0],[3,0]]}], **kw)
    case["required_ids"] = []
    b = module.compare_proposition_units(case, objectives=[], **kw)
    x,y = [r["methods"]["lexical"]["selective_claim"] for r in (a,b)]
    assert x["selected_claims"] == y["selected_claims"] == [[1,0]]
    assert y["audit"]["negative_false_accept"] is True


def test_selective_claim_no_score_abstains(monkeypatch):
    import semantic_vehicle_retrieval as module
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    case = _claim_subset_fixture()
    case["required_ids"] = []
    monkeypatch.setattr(module, "lexical_scores", lambda q,d:[0.]*len(d))
    r = module.compare_proposition_units(case, top_k=1, objectives=[],
        selective_claim_floors={"lexical":.01})
    chosen = r["methods"]["lexical"]["selective_claim"]
    assert chosen["status"] == "ABSTAIN_BELOW_FLOOR"
    assert not chosen["selected_claims"] and chosen["audit"]["negative_false_accept"] is False


@pytest.mark.parametrize("floors", [{}, {"neural":.1}, {"lexical":0},
                                    {"bm25":True}, {"lexical":float("nan")}])
def test_selective_claim_rejects_invalid_floor(floors):
    from semantic_vehicle_retrieval import compare_proposition_units
    from test_semantic_vehicle_expansion import _claim_subset_fixture
    with pytest.raises(ValueError,match="INVALID_SELECTIVE_CLAIM_FLOORS"):
        compare_proposition_units(_claim_subset_fixture(),top_k=1,
            objectives=[{"id":"a","claims":[[1,0],[3,0]]}],selective_claim_floors=floors)


@pytest.mark.parametrize("index", range(12))
def test_selective_claim_on_mixed_pilot_respects_budget_and_trace(index):
    import json
    from pathlib import Path
    from semantic_vehicle_retrieval import compare_proposition_units
    path = Path(__file__).resolve().parents[1] / "docs/fixtures/R01_PROPOSITION_MIXED_SYNTHETIC.json"
    row = json.loads(path.read_text(encoding="utf-8"))["cases"][index]
    for k in (1,2):
        r = compare_proposition_units(row["case"], top_k=k, objectives=row["objectives"],
            optional_claims=row["optional_claims"],
            selective_claim_floors={"lexical":1e-12,"bm25":1e-12,"trigram_cosine":1e-12})
        for arm in r["methods"].values():
            chosen = arm["selective_claim"]
            selected = {tuple(x) for x in chosen["selected_claims"]}
            assert len(selected) + chosen["unused_budget"] == arm["matched_claim_budget"]
            assert len(selected) <= arm["matched_claim_budget"]
            assert selected == {tuple(x["claim_ref"]) for x in chosen["realization"]["claim_trace"]}
            assert selected == ({tuple(x) for x in chosen["ranked_root_claims"]} |
                                {tuple(x) for x in chosen["context_only_claims"]})
            assert not chosen["semantic_dependencies_verified"]


def test_selective_mixed_report_preserves_baselines_and_budget_accounting():
    from lab_r01_proposition_units import run, METHODS, DIAGNOSTIC_FLOOR
    before, report = run(), run(selective=True)
    assert report["schema"] == "brainnet.r01.proposition_mixed_selective_report.v1"
    assert report["diagnostic_floors"] == dict.fromkeys(METHODS, DIAGNOSTIC_FLOOR)
    assert report["test_reused"] and report["no_calibration"] and report["paired_budgets"]
    assert not report["calibrated_abstention"] and not report["independent_test_verified"]
    assert not report["automatic_promotion"] and not report["action_authorized"]
    assert len(report["rows"]) == len(before["rows"]) == 24
    for k, methods in report["summary"].items():
        for method, arms in methods.items():
            assert arms["block"] == before["summary"][k][method]["block"]
            assert arms["claim"] == before["summary"][k][method]["claim"]
            selected = arms["selective_claim"]
            assert selected["budget"] == selected["emitted"] + selected["unused_budget"]
            assert selected["budget"] == arms["block"]["emitted"]
            assert sum(selected["statuses"].values()) == 12
            assert selected["required"] == 15 and selected["blocked"] == 0
            assert selected["negative_empty"] + selected["negative_false_accepts"] == 3
            assert 0 <= selected["positive_empty"] <= 9
            assert 0 <= selected["context_outside_oracle"] <= selected["context_only"] <= selected["emitted"]
            assert selected["context_outside_oracle"] <= selected["outside"]
            for key, delta in selected["delta_vs_fixed_claim"].items():
                assert delta == selected[key] - arms["claim"][key]


def test_selective_mixed_report_per_case_distinguishes_empty_and_partial():
    from lab_r01_proposition_units import run
    for row in run(selective=True)["rows"]:
        for arms in row["methods"].values():
            audit = arms["selective_claim"]
            status = arms["selection_status"]
            assert audit is not None
            assert arms["budget"] == audit["emitted_claims"] + arms["unused_budget"]
            assert bool(audit["emitted_claims"]) == (not status.startswith("ABSTAIN_"))
            assert audit["structural_verified"] == bool(audit["emitted_claims"])
            if status.startswith("PARTIAL_"):
                assert audit["emitted_claims"] > 0
            assert not audit["facts_verified"] and not audit["quality_verified"]


@pytest.mark.parametrize("index", range(16))
def test_source_proposition_diagnostic_annotation_and_budget(index):
    import json
    from pathlib import Path
    from semantic_vehicle_expansion import prepare_case, evaluate_proposition_coverage
    from semantic_vehicle_retrieval import compare_proposition_units
    from lab_r01_proposition_units import METHODS, DIAGNOSTIC_FLOOR
    path = Path(__file__).resolve().parents[1] / "docs/fixtures/R01_PROPOSITION_SOURCE_DIAGNOSTIC.json"
    corpus = json.loads(path.read_text(encoding="utf-8"))
    row = corpus["cases"][index]
    assert len(corpus["cases"]) == len({r["id"] for r in corpus["cases"]}) == 16
    assert len({r["source_group"] for r in corpus["cases"]}) == 4
    _, blocks, _ = prepare_case(row["case"], allow_empty_required=True)
    source = next(r["url"] for r in corpus["sources"] if r["group"] == row["source_group"])
    assert len(blocks)==3
    if row["source_group"] == "python-hashlib":
        assert list(blocks[3][2]) == [source+"#hash.digest_size", source+"#hashlib.file_digest"]
        assert all(ref == source for i, (_,_,refs) in blocks.items() if i != 3 for ref in refs)
    else:
        assert all(ref == source for _,_,refs in blocks.values() for ref in refs)
    required = [ref for objective in row["objectives"] for ref in objective["claims"]]
    oracle = evaluate_proposition_coverage(row["case"], selected_claims=required,
        objectives=row["objectives"], optional_claims=row["optional_claims"])
    assert oracle["acceptable_complete_selection"] and oracle["exact_required_selection"]
    for k in (1,2):
        r = compare_proposition_units(row["case"],top_k=k,objectives=row["objectives"],
            optional_claims=row["optional_claims"],selective_claim_floors=dict.fromkeys(METHODS,DIAGNOSTIC_FLOOR))
        for arm in r["methods"].values():
            chosen=arm["selective_claim"]
            assert chosen["audit"]["emitted_claims"] + chosen["unused_budget"] == arm["matched_claim_budget"]
            assert not chosen["context_only_claims"]
            assert not chosen["calibration_verified"]


def test_source_proposition_report_keeps_explicit_scope_and_all_cases():
    from lab_r01_proposition_units import run
    r=run(selective=True,source_backed=True)
    assert r["schema"]=="brainnet.r01.proposition_source_diagnostic.v1"
    assert r["source_backed"] and not r["synthetic"]
    assert not r["independent_test_verified"] and not r["facts_verified"]
    assert r["no_calibration"] and not r["automatic_promotion"]
    assert len(r["rows"])==32 and len(r["source_groups"])==4
    for methods in r["summary"].values():
        for arms in methods.values():
            for a in arms.values():
                assert a["cases"]==16 and a["positive_cases"]==12 and a["negative_cases"]==4
                assert a["required"]==20


@pytest.mark.parametrize("convention",["minilm","e5"])
def test_c3_s02_uses_shared_embedding_backend_without_generation(convention):
    import io,json
    from unittest.mock import Mock
    from inference_backend import HTTPInferenceBackend
    from semantic_vehicle_retrieval import OllamaBatchEncoder
    model="all-minilm:latest" if convention=="minilm" else "multilingual-e5-small:latest"
    reply={"model":model,"embeddings":[[1,0],[.8,.2],[-1,0],[1,0]],"prompt_eval_count":37}
    opener=Mock(return_value=io.BytesIO(json.dumps(reply).encode()))
    backend=HTTPInferenceBackend("http://127.0.0.1:11435",model,"ollama",opener=opener)
    encoder=OllamaBatchEncoder(backend,model,convention=convention)
    result=compare(fixture(),top_k=2,encode=encoder,encoder_id=model)
    assert result["neural"]["selected_ids"]==[3,1]
    req=opener.call_args.args[0]
    payload=json.loads(req.data)
    assert req.full_url.endswith("/api/embed") and payload["truncate"] is False
    assert len(payload["input"])==4 and "prompt" not in payload
    if convention=="e5":
        assert payload["input"][0].startswith("query: ")
        assert all(x.startswith("passage: ") for x in payload["input"][1:])
    assert encoder.last_receipt["input_tokens"]==37
    assert encoder.last_receipt["generation_calls"]==0
    assert not result["automatic_promotion"]
    opener.assert_called_once()


@pytest.mark.parametrize("change",[
    {"embeddings":[[1,0]]},
    {"embeddings":[[1,0],[0,0]]},
    {"embeddings":[[1,0],[1,2,3]]},
    {"embeddings":[[1,0],[True,2]]},
    {"embeddings":[[1,0],[float("nan"),2]]},
    {"model":"different"},
])
def test_c3_embedding_transport_refuses_invalid_receipts(change):
    import io,json
    from unittest.mock import Mock
    from inference_backend import HTTPInferenceBackend,EmbeddingRequest,InvalidResponse
    data={"model":"all-minilm:latest","embeddings":[[1,0],[0,1]],**change}
    opener=Mock(return_value=io.BytesIO(json.dumps(data).encode()))
    backend=HTTPInferenceBackend("http://127.0.0.1:11435","all-minilm:latest","ollama",opener=opener)
    with pytest.raises(InvalidResponse) as err:
        backend.embed(EmbeddingRequest(("a","b"),request_id="fixture"))
    assert err.value.request_id=="fixture" and not backend.cancel("fixture")
    opener.assert_called_once()


def test_c3_embedding_transport_respects_cancel_role_and_backend():
    import threading
    from unittest.mock import Mock
    from inference_backend import (HTTPInferenceBackend,EmbeddingRequest,ConfigurationError,
                                   InferenceCancelled,UnsupportedOperation)
    opener=Mock(side_effect=AssertionError("no HTTP"))
    b=HTTPInferenceBackend("http://127.0.0.1:11435","all-minilm:latest","ollama",opener=opener)
    event=threading.Event()
    event.set()
    with pytest.raises(InferenceCancelled):
        b.embed(EmbeddingRequest(("a",),cancellation_event=event,request_id="cancel"))
    assert not b.cancel("cancel")
    for req in (EmbeddingRequest(("a",),model="qwen2.5:7b"),EmbeddingRequest(()),
                EmbeddingRequest(("a",)*18),EmbeddingRequest((" ",))):
        with pytest.raises(ConfigurationError): b.embed(req)
    ll=HTTPInferenceBackend("http://127.0.0.1:8080","all-minilm:latest","llamacpp",opener=opener)
    with pytest.raises(UnsupportedOperation): ll.embed(EmbeddingRequest(("a",)))
    opener.assert_not_called()


@pytest.mark.parametrize("missing_count",[False,True])
def test_c3_local_pilot_reuses_frozen_calibration_and_accounts_all_batches(missing_count):
    import io,json
    from unittest.mock import Mock
    from inference_backend import HTTPInferenceBackend
    from semantic_vehicle_retrieval import OllamaBatchEncoder,run_ollama_pilot
    rows=_selective_calibration_fixture()
    counts=[]
    def reply(req,timeout):
        payload=json.loads(req.data)
        n=len(payload["input"])
        counts.append(n)
        data={"model":"all-minilm:latest","embeddings":[[1.,0.]]+[[1.,float(i+1)] for i in range(n-1)]}
        if not missing_count or len(counts)!=3:
            data["prompt_eval_count"]=10
        return io.BytesIO(json.dumps(data).encode())
    opener=Mock(side_effect=reply)
    backend=HTTPInferenceBackend("http://127.0.0.1:11435","all-minilm:latest","ollama",opener=opener)
    encoder=OllamaBatchEncoder(backend,"all-minilm:latest",convention="minilm")
    report=run_ollama_pilot(rows,encoder=encoder)
    assert report["encoder_batches"]==opener.call_count==len(rows)==16
    assert report["input_tokens"]==(None if missing_count else 160)
    assert report["token_counted_batches"]==(15 if missing_count else 16)
    assert report["generation_calls"]==0 and report["embedding_dimension"]==2
    assert report["calibration"]["methods"]["neural"]["test"]["cases"]==8
    expected=calibrate_classical_pilot_for_test(rows)
    for method in expected["methods"]:
        assert report["calibration"]["methods"][method]==expected["methods"][method]
    assert not report["automatic_promotion"] and not report["model_digest_verified"]


def test_c3_local_pilot_does_not_calibrate_if_encoder_fails():
    from unittest.mock import Mock
    from inference_backend import HTTPInferenceBackend
    from semantic_vehicle_retrieval import OllamaBatchEncoder,run_ollama_pilot
    opener=Mock(side_effect=OSError("offline"))
    backend=HTTPInferenceBackend("http://127.0.0.1:11435","all-minilm:latest","ollama",opener=opener)
    encoder=OllamaBatchEncoder(backend,"all-minilm:latest",convention="minilm")
    with pytest.raises(ValueError,match="CALIBRATION_ENCODER_UNAVAILABLE"):
        run_ollama_pilot(_selective_calibration_fixture(),encoder=encoder)
    opener.assert_called_once()

def test_qwen3_embedding_uses_instruction_and_cpu():
    import io
    import json
    from unittest.mock import Mock
    from inference_backend import HTTPInferenceBackend
    from semantic_vehicle_retrieval import OllamaBatchEncoder
    model = "qwen3-embedding:0.6b-q8"
    opener = Mock(return_value=io.BytesIO(json.dumps({
        "model": model, "embeddings": [[1, 0], [0, 1]]
    }).encode()))
    backend = HTTPInferenceBackend("http://127.0.0.1:11435", model, "ollama", opener=opener)
    encoder = OllamaBatchEncoder(backend, model, convention="qwen3")
    encoder("O que é um lápis?", ["Um lápis serve para escrever."])
    body = json.loads(opener.call_args.args[0].data)
    assert body["input"] == [
        "Instruct: Retrieve Portuguese passages relevant to the query.\nQuery:O que é um lápis?",
        "Um lápis serve para escrever.",
    ]
    assert body["options"] == {"num_gpu": 0}
    assert body["truncate"] is False
    with pytest.raises(ValueError, match="ENCODER_CONVENTION_MISMATCH"):
        OllamaBatchEncoder(backend, model, convention="e5")
