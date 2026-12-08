from types import SimpleNamespace as NS
import pytest
from semantic_vehicle_expansion import prepare_case, select, assemble, run_case


def fixture():
    def block(i, subject, obj):
        return {"id": i, "description": subject,
                "plan": {"title": subject, "sections": [{"heading": "Definição", "claims": [
                    {"subject": subject, "number": "singular", "predicate": "is_a",
                     "object": obj, "connector": "none"}]}]},
                "evidence_refs": ["fixture:"+str(i)]}
    return {"question": "Explique o lápis", "blocks": [
        block(1,"O lápis","um instrumento de escrita"),
        block(2,"A mesa","um móvel"),
        block(3,"O grafite","um material de escrita")], "required_ids": [1,3]}


def test_assembly_existing_vehicle_and_refs():
    _, blocks, _ = prepare_case(fixture())
    text, refs = assemble([3,1], blocks)
    assert text.index("O grafite é") < text.index("O lápis é")
    assert "A mesa é" not in text
    assert refs == ["fixture:3","fixture:1"]


@pytest.mark.parametrize("raw", ['{"ids":[1,1]}','{"ids":[99]}','{"ids":[true]}','{"ids":[]}',
                                  '{"ids":[1],"extra":1}'])
def test_invalid_selection(raw):
    _, blocks, _ = prepare_case(fixture())
    with pytest.raises(ValueError):
        select(raw,blocks)


def test_reject_duplicate_claim_and_missing_reference():
    case=fixture()
    case["blocks"][0]["evidence_refs"]=[]
    with pytest.raises(ValueError):
        prepare_case(case)
    case=fixture()
    case["blocks"][1]["plan"]=case["blocks"][0]["plan"]
    with pytest.raises(ValueError):
        prepare_case(case)


def test_neural_contract_counts_and_hidden_oracle():
    calls=[]
    def generate(model,prompt,cap,structured):
        calls.append((model,prompt,cap,structured))
        assert "required_ids" not in prompt
        if structured:
            return NS(text='{"ids":[3,1]}',input_tokens=120,output_tokens=10,finish_reason="stop")
        return NS(text="Resposta de controle.",input_tokens=350,output_tokens=9,finish_reason="stop")
    result=run_case(fixture(),generate=generate,count_tokens=lambda s:len(s.split()),
                    planner_model="small",baseline_model="large")
    assert len(calls)==2 and calls[0][2]==1000 and calls[1][2]==4096
    assert result["oracle_selection_complete"] and result["hybrid"]["neural_output_tokens"]==10
    assert result["hybrid"]["neural_input_tokens"]==120
    assert result["baseline"]["neural_input_tokens"]==350
    assert result["expansion_ratio"]==result["hybrid"]["reference_output_tokens"]/10
    assert not result["facts_verified"] and not result["quality_verified"]
    assert not result["target_4000_surface_tokens"]


def test_no_retry_or_baseline_on_truncated_plan():
    calls=[]
    def generate(*args):
        calls.append(args)
        return NS(text='{"ids":[1]}',input_tokens=20,output_tokens=1000,finish_reason="length")
    with pytest.raises(ValueError,match="PLANNER_NOT_COMPLETE"):
        run_case(fixture(),generate=generate,count_tokens=lambda _:1,planner_model="small",baseline_model="large")
    assert len(calls)==1


# R01 published source pilot: run the actual Python parser, realizer and
# lexical selector, not just the remote JS approximation.
def _r01_pilot():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "docs" / "fixtures"
    corpus = json.loads((root / "R01_S01_SOURCE_PILOT.json").read_text(encoding="utf-8"))
    diagnostic = json.loads((root / "R01_S01_LEXICAL_DIAGNOSTIC.json").read_text(encoding="utf-8"))
    return corpus["cases"], {row["id"]: row for row in diagnostic["rows"]}


@pytest.mark.parametrize("index", range(12))
def test_r01_source_pilot_preflight(index):
    from semantic_vehicle_retrieval import compare
    cases, diagnostic = _r01_pilot()
    assert len(cases) == len(diagnostic) == 12
    row = cases[index]
    case = row["case"]
    _, blocks, required = prepare_case(case)
    assert len(blocks) == 5 and 1 <= len(required) <= 2
    ids = case["required_ids"]
    text, refs = assemble(ids, blocks)
    expected_refs = [ref for i in ids for ref in blocks[i][2]]
    assert text.strip() and refs == expected_refs
    assert all(ref.startswith("https://docs.python.org/3.12/") for ref in refs)
    assert 2 <= len(refs) <= 6
    # Reference claims must be complete in the deterministic realizer.
    for i in ids:
        for _, claims in blocks[i][1].sections:
            for claim in claims:
                assert claim.object in text
    for k in (1, 2, 3):
        result = compare(case, top_k=k)
        baseline = result["lexical"]
        frozen = diagnostic[row["id"]]["results"][k-1]
        assert baseline["selected_ids"] == frozen["ids"]
        assert baseline["precision"] == pytest.approx(frozen["precision"])
        assert baseline["recall"] == pytest.approx(frozen["recall"])
        assert baseline["structural_verified"]
        assert result["neural"] is None
        assert not result["facts_verified"] and not result["quality_verified"]
        assert not result["automatic_promotion"] and not result["action_authorized"]


def test_context_preflight_checks_both_prompts_before_neural_call():
    calls = []
    def generate(*args):
        calls.append(args)
        pytest.fail("model called despite insufficient context")
    with pytest.raises(ValueError, match="REFERENCE_CONTEXT_BUDGET_EXCEEDED"):
        run_case(fixture(), generate=generate, count_tokens=lambda _: 100,
                 planner_model="small", baseline_model="large", context_tokens=4096)
    assert not calls


@pytest.mark.parametrize("context", [True, 0, 32769])
def test_invalid_context_budget(context):
    from semantic_vehicle_expansion import check_context_budget
    with pytest.raises(ValueError, match="INVALID_CONTEXT_BUDGET"):
        check_context_budget("test", 1000, count_tokens=lambda _: 2, context_tokens=context)


@pytest.mark.parametrize("finish,body,out,complete", [
    ("stop", "Resposta.", 5, True),
    ("length", "Resposta parcial.", 4096, False),
    (None, "Resposta.", 5, False),
    ("stop", " ", 5, False),
    ("stop", "Resposta.", 0, False),
])
def test_baseline_completion_and_token_accounting(finish, body, out, complete):
    def generate(model,prompt,cap,structured):
        if structured:
            return NS(text='{"ids":[1,3]}',input_tokens=100,output_tokens=10,finish_reason="stop")
        return NS(text=body,input_tokens=300,output_tokens=out,finish_reason=finish)
    r = run_case(fixture(), generate=generate,count_tokens=lambda _: 100,
                 planner_model="small",baseline_model="large",context_tokens=8192)
    assert r["baseline_complete"] == complete
    assert r["comparison_complete"] == complete
    assert r["hybrid"]["neural_total_tokens"] == 110
    assert r["baseline"]["neural_total_tokens"] == 300 + out
    assert r["context_preflight"]["reference_input_estimates"] == {"planner":100,"baseline":100}
    assert r["context_preflight"]["reported_totals_within_budget"]
    assert not r["context_preflight"]["backend_context_verified"]
    assert (r["status"] == "INCOMPLETE_COMPARISON") == (not complete)
    assert not r["facts_verified"] and not r["speedup_verified"]


def test_reported_context_overrun_marks_comparison_incomplete():
    def generate(model,prompt,cap,structured):
        if structured:
            return NS(text='{"ids":[1,3]}',input_tokens=100,output_tokens=10,finish_reason="stop")
        return NS(text="Resposta.",input_tokens=8190,output_tokens=10,finish_reason="stop")
    r = run_case(fixture(),generate=generate,count_tokens=lambda _:100,
                 planner_model="small",baseline_model="large",context_tokens=8192)
    assert r["baseline_complete"]
    assert not r["comparison_complete"]
    assert not r["context_preflight"]["reported_totals_within_budget"]


def test_baseline_output_over_cap_is_rejected():
    def generate(model,prompt,cap,structured):
        if structured:
            return NS(text='{"ids":[1]}',input_tokens=100,output_tokens=10,finish_reason="stop")
        return NS(text="Resposta.",input_tokens=200,output_tokens=4097,finish_reason="stop")
    with pytest.raises(ValueError,match="BASELINE_BUDGET_EXCEEDED"):
        run_case(fixture(),generate=generate,count_tokens=lambda _:100,
                 planner_model="small",baseline_model="large")


@pytest.mark.parametrize("text,finish,out,error", [
    ('```json\n{"ids":[1]}\n```', "stop", 12, "INVALID_SELECTION_JSON"),
    ('{"ids":[99]}', "stop", 8, "INVALID_SELECTION_IDS"),
    ('{"ids":[1]}', "length", 96, "PLANNER_NOT_COMPLETE"),
    ("", "stop", 0, "EMPTY_PLANNER_OUTPUT"),
])
def test_diagnostic_direct_control_preserves_failed_planner(text, finish, out, error):
    calls = []
    def generate(model, prompt, cap, structured):
        calls.append((model, structured))
        assert "required_ids" not in prompt
        if structured:
            return NS(text=text, input_tokens=100, output_tokens=out, finish_reason=finish)
        return NS(text="Controle independente.", input_tokens=200, output_tokens=5, finish_reason="stop")
    r = run_case(fixture(), generate=generate, count_tokens=lambda _: 100,
                 planner_model="small", baseline_model="large", context_tokens=8192,
                 diagnostic_baseline_on_selection_failure=True)
    assert calls == [("small", True), ("large", False)]
    assert r["status"] == "INCOMPLETE_COMPARISON"
    assert r["baseline_complete"] and not r["comparison_complete"]
    assert r["hybrid"] is None and r["expansion_ratio"] is None
    assert not r["planner_selection_valid"] and r["planner_selection_error"] == error
    assert r["planner_attempt"]["neural_total_tokens"] == 100 + out
    assert r["baseline"]["neural_total_tokens"] == 205
    assert not r["oracle_selection_complete"] and not r["target_4000_surface_tokens"]
    assert not r["quality_verified"] and not r["speedup_verified"]


def test_diagnostic_does_not_swallow_backend_or_budget_failure():
    calls = []
    def generate(model, prompt, cap, structured):
        calls.append(structured)
        raise ValueError("BACKEND_UNAVAILABLE")
    with pytest.raises(ValueError, match="BACKEND_UNAVAILABLE"):
        run_case(fixture(), generate=generate, count_tokens=lambda _: 1,
                 planner_model="small", baseline_model="large",
                 diagnostic_baseline_on_selection_failure=True)
    assert calls == [True]


def test_structurally_valid_selection_can_still_be_semantically_wrong():
    def generate(model, prompt, cap, structured):
        return (NS(text='{"ids":[1,2,3]}', input_tokens=100, output_tokens=10, finish_reason="stop")
                if structured else
                NS(text="Controle.", input_tokens=200, output_tokens=5, finish_reason="stop"))
    r = run_case(fixture(), generate=generate, count_tokens=lambda _: 100,
                 planner_model="small", baseline_model="large",
                 diagnostic_baseline_on_selection_failure=True)
    assert r["planner_selection_valid"] and r["comparison_complete"]
    assert r["hybrid"]["selection_recall"] == 1
    assert r["hybrid"]["selection_precision"] == pytest.approx(2/3)
    assert not r["oracle_selection_complete"] and not r["quality_verified"]


@pytest.mark.parametrize("raw", [
    '{"ids":[1],"ids":[3]}',
    '{"ids":[1],"ids":[1]}',
    '{"ids":[1],"\\u0069ds":[3]}',
])
def test_duplicate_selection_keys_are_not_silently_overwritten(raw):
    _, blocks, _ = prepare_case(fixture())
    with pytest.raises(ValueError, match="DUPLICATE_SELECTION_KEY"):
        select(raw, blocks)


@pytest.mark.parametrize("ids", [[], [1,1], [1,99], [True], [1.0], "1", None])
def test_direct_assembly_rejects_invalid_selection_before_realization(ids, monkeypatch):
    import semantic_vehicle_expansion as module
    _, blocks, _ = prepare_case(fixture())
    def fail(*args, **kwargs):
        pytest.fail("realizer invoked with invalid selection")
    monkeypatch.setattr(module, "realize", fail)
    with pytest.raises(ValueError, match="INVALID_SELECTION_IDS"):
        assemble(ids, blocks)


def test_diagnostic_duplicate_key_does_not_create_hybrid():
    calls = []
    def generate(model, prompt, cap, structured):
        calls.append(structured)
        return (NS(text='{"ids":[1],"ids":[3]}', input_tokens=100, output_tokens=12, finish_reason="stop")
                if structured else
                NS(text="Controle.", input_tokens=200, output_tokens=5, finish_reason="stop"))
    r = run_case(fixture(), generate=generate, count_tokens=lambda _: 100,
                 planner_model="small", baseline_model="large",
                 diagnostic_baseline_on_selection_failure=True)
    assert calls == [True, False]
    assert r["planner_selection_error"] == "DUPLICATE_SELECTION_KEY"
    assert r["hybrid"] is None and not r["comparison_complete"]
    assert r["baseline_complete"] and r["expansion_ratio"] is None


def test_proposition_audit_partial_objective_and_unrelated_claims():
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    objectives = [{"id":"definition","claims":[[1,0],[3,0]]}]
    r = evaluate_proposition_coverage(fixture(), [1,2], objectives=objectives)
    assert r["covered_required"] == 1 and r["required_recall"] == .5
    assert r["missing_required_claims"] == [[3,0]]
    assert r["outside_oracle_claims"] == [[2,0]]
    assert r["annotated_relevance_precision"] == .5
    assert r["objectives_complete"] == 0 and not r["acceptable_complete_selection"]
    assert r["structural_verified"] and not r["semantic_verified"]


def test_proposition_audit_optional_context_does_not_count_as_required():
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    objectives = [{"id":"definition","claims":[[1,0]]},
                  {"id":"material","claims":[[3,0]]}]
    r = evaluate_proposition_coverage(fixture(), [3,1,2],
                                     objectives=objectives, optional_claims=[[2,0]])
    assert r["required_recall"] == r["annotated_relevance_precision"] == 1
    assert r["all_objectives_complete"] and r["objectives_complete"] == 2
    assert r["optional_emitted"] == 1 and not r["outside_oracle_claims"]
    assert r["acceptable_complete_selection"] and not r["exact_required_selection"]


def test_proposition_audit_abstention_is_not_structural_realization():
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    case = fixture()
    case["required_ids"] = []
    r = evaluate_proposition_coverage(case, [], objectives=[])
    assert r["acceptable_complete_selection"] and not r["negative_false_accept"]
    assert r["required_recall"] is None and r["annotated_relevance_precision"] is None
    assert not r["structural_verified"] and not r["all_objectives_complete"]
    r = evaluate_proposition_coverage(case, [1], objectives=[])
    assert r["negative_false_accept"] and r["outside_oracle_claims"] == [[1,0]]
    assert not r["acceptable_complete_selection"]


@pytest.mark.parametrize("objectives,optional", [
    ([{"id":"a","claims":[[1,0],[1,0]]}], []),
    ([{"id":"a","claims":[[1,0],[3,1]]}], []),
    ([{"id":"a","claims":[[True,0],[3,0]]}], []),
    ([{"id":"a","claims":[[1,0]]}], []),
    ([{"id":"a","claims":[[1,0],[3,0]]}], [[3,0]]),
    ([{"id":"a","claims":[[1,0]]},{"id":"a","claims":[[3,0]]}], []),
])
def test_proposition_audit_rejects_invalid_oracle(objectives, optional):
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    with pytest.raises(ValueError):
        evaluate_proposition_coverage(fixture(), [1,3], objectives=objectives,
                                      optional_claims=optional)


def test_proposition_audit_counts_shared_requirements_only_once():
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    r = evaluate_proposition_coverage(fixture(), [1,3], objectives=[
        {"id":"a","claims":[[1,0],[3,0]]}, {"id":"b","claims":[[3,0]]}])
    assert r["required_claims"] == r["covered_required"] == 2
    assert r["objectives_complete"] == 2
    assert not r["facts_verified"] and not r["action_authorized"]


def test_proposition_audit_reuses_realizer_and_rejects_invalid_selection():
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    objectives = [{"id":"a","claims":[[1,0],[3,0]]}]
    with pytest.raises(ValueError, match="INVALID_SELECTION_IDS"):
        evaluate_proposition_coverage(fixture(), [1,1], objectives=objectives)


@pytest.mark.parametrize("index", range(12))
def test_r01_proposition_oracle_contract(index):
    import json
    from pathlib import Path
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    root = Path(__file__).resolve().parents[1] / "docs" / "fixtures"
    corpus = json.loads((root / "R01_S01_SOURCE_PILOT.json").read_text(encoding="utf-8"))
    labels = json.loads((root / "R01_PROPOSITION_ORACLE.json").read_text(encoding="utf-8"))
    row = corpus["cases"][index]
    oracle = {r["id"]:r for r in labels["cases"]}[row["id"]]
    r = evaluate_proposition_coverage(row["case"], row["case"]["required_ids"],
        objectives=oracle["objectives"], optional_claims=oracle["optional_claims"])
    assert r["acceptable_complete_selection"] and r["all_objectives_complete"]
    assert r["required_recall"] == r["annotated_relevance_precision"] == 1
    assert not r["facts_verified"] and not r["quality_verified"]


@pytest.mark.parametrize("variant", range(2))
@pytest.mark.parametrize("index", range(12))
def test_r01_replay_frozen_proposition_receipts(variant, index):
    import json
    from pathlib import Path
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    root = Path(__file__).resolve().parents[1] / "docs" / "fixtures"
    report = json.loads((root / "R01_PROPOSITION_REPLAY.json").read_text(encoding="utf-8"))["variants"][variant]
    source = json.loads((root / report["fixture"]).read_text(encoding="utf-8"))
    labels = json.loads((root / "R01_PROPOSITION_ORACLE.json").read_text(encoding="utf-8"))
    row = report["cases"][index]
    case = {r["id"]: r["case"] for r in source["cases"]}[row["id"]]
    oracle = {r["id"]: r for r in labels["cases"]}[row["original_id"]]
    for arms in row["methods"].values():
        for expected in arms:
            actual = evaluate_proposition_coverage(case, expected["selected_ids"],
                objectives=oracle["objectives"], optional_claims=oracle["optional_claims"])
            assert actual["required_claims"] == expected["required"]
            assert actual["covered_required"] == expected["covered"]
            assert actual["emitted_claims"] == expected["emitted"]
            assert len(actual["outside_oracle_claims"]) == expected["outside"]
            assert len(actual["objectives"]) == expected["objectives"]
            assert actual["objectives_complete"] == expected["objectives_complete"]
            assert actual["all_objectives_complete"] == expected["complete"]
            assert actual["acceptable_complete_selection"] == expected["acceptable_complete"]
            assert not actual["facts_verified"] and not actual["automatic_promotion"]


def _claim_subset_fixture():
    case = fixture()
    block = case["blocks"][0]
    claims = block["plan"]["sections"][0]["claims"]
    claims.extend([
        {"subject":"O lápis","number":"singular","predicate":"has_function",
         "object":"desenhar","connector":"none"},
        {"subject":"O lápis","number":"singular","predicate":"has_part",
         "object":"uma borracha","connector":"addition"},
    ])
    block["evidence_refs"] = ["fixture:def","fixture:draw","fixture:eraser"]
    return case


def test_claim_subset_realizes_only_selected_propositions_with_exact_trace():
    from semantic_vehicle_expansion import assemble_propositions
    _, blocks, _ = prepare_case(_claim_subset_fixture())
    r = assemble_propositions([[3,0],[1,1]], blocks)
    assert r["selected_claims"] == [[1,1],[3,0]]
    assert "desenhar" in r["text"] and "material de escrita" in r["text"]
    assert "um instrumento de escrita" not in r["text"]
    assert "borracha" not in r["text"]
    assert [t["source_ref"] for t in r["claim_trace"]] == ["fixture:draw","fixture:3"]
    for t, obj in zip(r["claim_trace"], ["desenhar","um material de escrita"]):
        assert r["text"][t["object_start"]:t["object_end"]] == obj
    assert r["structural_verified"] and not r["semantic_dependencies_verified"]
    assert not r["facts_verified"] and not r["action_authorized"]


def test_claim_subset_rejects_missing_connector_predecessor():
    from semantic_vehicle_expansion import assemble_propositions
    _, blocks, _ = prepare_case(_claim_subset_fixture())
    with pytest.raises(ValueError, match="PROPOSITION_CONTEXT_REQUIRED"):
        assemble_propositions([[1,2]], blocks)
    r = assemble_propositions([[1,2],[1,1]], blocks)
    assert r["selected_claims"] == [[1,1],[1,2]]
    assert "Além disso" in r["text"]


@pytest.mark.parametrize("selection", [None, [[1,0],[1,0]], [[1,99]], [[True,0]],
                                       [[1,-1]], [[9,0]], [(1,0)], [1]])
def test_claim_subset_rejects_invalid_selection(selection):
    from semantic_vehicle_expansion import assemble_propositions
    _, blocks, _ = prepare_case(_claim_subset_fixture())
    with pytest.raises(ValueError, match="INVALID_PROPOSITION_SELECTION"):
        assemble_propositions(selection, blocks)


def test_claim_subset_empty_is_abstention():
    from semantic_vehicle_expansion import assemble_propositions
    _, blocks, _ = prepare_case(_claim_subset_fixture())
    r = assemble_propositions([], blocks)
    assert r["status"] == "ABSTAIN_EMPTY_SELECTION"
    assert r["text"] is None and r["claim_trace"] == []
    assert not r["structural_verified"]


def test_claim_subset_audit_distinguishes_partial_block_and_exact_required():
    from semantic_vehicle_expansion import evaluate_proposition_coverage
    case = _claim_subset_fixture()
    objectives = [{"id":"definition","claims":[[1,0]]},
                  {"id":"material","claims":[[3,0]]}]
    full = evaluate_proposition_coverage(case, [1,3], objectives=objectives)
    subset = evaluate_proposition_coverage(case, selected_claims=[[1,0],[3,0]],
                                           objectives=objectives)
    assert full["outside_oracle_claims"] == [[1,1],[1,2]]
    assert subset["outside_oracle_claims"] == []
    assert subset["selection_unit"] == "claim"
    assert subset["all_objectives_complete"] and subset["exact_required_selection"]
    partial = evaluate_proposition_coverage(case, selected_claims=[[1,1],[3,0]],
                                            objectives=objectives)
    assert partial["missing_required_claims"] == [[1,0]]
    assert not partial["all_objectives_complete"]
    with pytest.raises(ValueError, match="AMBIGUOUS_SELECTION_MODE"):
        evaluate_proposition_coverage(case, [1], selected_claims=[[1,0]], objectives=objectives)


@pytest.mark.parametrize("reported,shown",[(None,"não informados"),(0,"0"),(23,"23"),
                                             (True,"não informados"),(-1,"não informados"),
                                             ("23","não informados")])
def test_daily_vehicle_footer_never_equates_legacy_subtotal_with_total(reported,shown):
    from moac_vehicle import chat_footer
    meta={"path":"chat_benchmark_plan","mode":"auto","words":4,
          "benchmark":{"chars":400,"limit":400,"fill":1.0,"token_cap":264,
                       "truncated":False,"size_eligible":True}}
    budget={"token_usage":{"reported":reported,"estimated":80},
            "inference_calls_used":2,"selected_model":"fixture"}
    before=repr(budget)
    text=chat_footer(meta,budget,1.0)
    assert "tokens de saída reportados (subtotal) "+shown+" ·" in text
    assert "custo total desconhecido" in text
    assert "Razão caracteres/token omitida" in text
    assert "caracteres por token de saída reportado" not in text
    assert "400.0 caracteres/s" in text
    assert repr(budget)==before


def _cost_footer_fixture():
    return {"schema":"brainnet.neural_cost.v1","inference_operations":2,
            "untracked_inference_reservations":0,"tool_operations":1,
            "input_reported_operations":2,"output_reported_operations":2,
            "unconfirmed_operations":0,"input_subtotal":60,"output_subtotal":20,
            "complete":True,"total_tokens":80}


def test_daily_vehicle_footer_complete_neural_cost_includes_input_and_output():
    from moac_vehicle import chat_footer
    budget={"neural_cost":_cost_footer_fixture(),"token_usage":{"reported":20},
            "inference_calls_used":2}
    meta={"path":"chat_benchmark_plan","mode":"auto","words":4,
          "benchmark":{"chars":400,"limit":400,"fill":1.0,"token_cap":264,
                       "truncated":False,"size_eligible":True}}
    text=chat_footer(meta,budget,1.0)
    assert "tokens de entrada reportados (subtotal) 60 (2/2 operações)" in text
    assert "tokens de saída reportados (subtotal) 20 (2/2 operações)" in text
    assert "total de tokens neurais rastreados 80" in text
    assert "5.00 caracteres por token neural rastreado (entrada + saída" in text
    assert "custo total desconhecido" not in text


@pytest.mark.parametrize("change,used",[
    ({"input_reported_operations":1,"input_subtotal":30,"complete":False,"total_tokens":None},2),
    ({"untracked_inference_reservations":1,"complete":False,"total_tokens":None},3),
    ({"unconfirmed_operations":1,"complete":False,"total_tokens":None},2),
    ({"total_tokens":79},2),({"input_subtotal":True},2),({"complete":1},2),
    ({"output_reported_operations":3},2),({},3),
])
def test_daily_vehicle_footer_rejects_partial_or_inconsistent_neural_total(change,used):
    from moac_vehicle import chat_footer
    receipt={**_cost_footer_fixture(),**change}
    meta={"path":"chat_benchmark_plan","mode":"auto","words":4,
          "benchmark":{"chars":400,"limit":400,"fill":1.0,"token_cap":264,
                       "truncated":False,"size_eligible":True}}
    text=chat_footer(meta,{"neural_cost":receipt,"token_usage":{"reported":20},
                           "inference_calls_used":used},1.)
    assert "custo total desconhecido" in text
    assert "Razão caracteres/token omitida" in text
    assert "total de tokens neurais rastreados" not in text


def test_daily_vehicle_footer_complete_zero_never_divides():
    from moac_vehicle import chat_footer
    receipt={**_cost_footer_fixture(),"input_subtotal":0,"output_subtotal":0,"total_tokens":0}
    meta={"path":"chat_benchmark_plan","mode":"auto","words":0,
          "benchmark":{"chars":0,"limit":400,"fill":0.,"token_cap":264,
                       "truncated":False,"size_eligible":False}}
    text=chat_footer(meta,{"neural_cost":receipt,"inference_calls_used":2},1.)
    assert "total de tokens neurais rastreados 0" in text
    assert "Razão caracteres/token indefinida" in text


def test_c3_closure_real_budget_snapshot_reaches_daily_footer():
    import time, threading
    from adaptive_resource_controller import SharedTaskBudget, ExecutionLimits
    from moac_vehicle import chat_footer
    budget=SharedTaskBudget("closure","BALANCED",time.monotonic()+60,threading.Event(),ExecutionLimits(1,5,0,500))
    first=budget.begin_inference(estimated_tokens=20)
    second=budget.begin_inference(estimated_tokens=20)
    budget.finish_inference(first,reported_tokens=0,reported_input_tokens=12)
    budget.finish_inference(second,reported_tokens=7,confirmed=False)
    tool=budget.begin_tool("fixture")
    budget.finish_inference(tool,reported_tokens=999,reported_input_tokens=999)
    meta={"path":"chat_benchmark_plan","mode":"auto","words":4,
          "benchmark":{"chars":400,"limit":400,"fill":1.0,"token_cap":264,
                       "truncated":False,"size_eligible":True}}
    partial=chat_footer(meta,budget.snapshot(),1.)
    assert "custo total desconhecido" in partial
    assert "tokens de entrada reportados (subtotal) 12 (1/2 operações)" in partial
    assert "tokens de saída reportados (subtotal) 7 (2/2 operações)" in partial
    budget.finish_inference(second,reported_tokens=7,reported_input_tokens=0)
    budget.finish_inference(second,reported_tokens=999,reported_input_tokens=999)
    complete=chat_footer(meta,budget.snapshot(),1.)
    assert "total de tokens neurais rastreados 19" in complete
    assert "ferramentas 1" in complete
    assert "21.05 caracteres por token neural rastreado" in complete
