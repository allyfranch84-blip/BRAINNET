import json
from unittest.mock import Mock
from moac_vehicle import parse_plan,realize,verify_realization,plan_candidates,topic_command
from inference_backend import InferenceResult
from conversation_policy import extended_chat_limit

def sample():
    return {"title":"Um mundo fictício","sections":[
        {"heading":"Estrutura","claims":[{"subject":"O Nexor","number":"singular","predicate":"has_part","object":"um Tavor","connector":"none"},{"subject":"Os Tavor","number":"plural","predicate":"has_function","object":"transportar luz","connector":"addition"}]},
        {"heading":"Ambiente","claims":[{"subject":"A cidade","number":"singular","predicate":"has_part","object":"uma torre","connector":"none"},{"subject":"A torre","number":"singular","predicate":"depends_on","object":"energia","connector":"none"}]},
        {"heading":"Uso","claims":[{"subject":"O Nexor","number":"singular","predicate":"uses","object":"energia","connector":"none"},{"subject":"O Tavor","number":"singular","predicate":"enables","object":"comunicação","connector":"none"}]}]}

def test_realizer_novel_composition_and_span_map():
    p=parse_plan(json.dumps(sample()))
    text,spans=realize(p)
    assert "O Nexor possui um Tavor." in text
    assert "Além disso, os Tavor têm como função transportar luz." in text
    assert len(spans)==6 and verify_realization(p,text,spans)
    assert text[spans[0]["start"]:spans[0]["end"]]=="O Nexor possui um Tavor."
    assert not verify_realization(p,text+" extra",spans)

def test_invalid_plan_and_limits():
    import pytest
    q=sample();q["sections"][0]["claims"][0]["object"]="Texto. Outra frase."
    with pytest.raises(ValueError):parse_plan(json.dumps(q))
    assert extended_chat_limit(16384)["num_predict"]==16384
    assert extended_chat_limit(16384)["num_ctx"]==24576
    with pytest.raises(ValueError):extended_chat_limit(1000000)
    assert topic_command("/veículo depois")==("depois","")

def test_bridge_same_plan_no_inference_after_and_learns():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._active_workspace_chat="trial"
    b._budgeted_conversation=Mock(side_effect=[
        InferenceResult("x","local",json.dumps(sample()),"ollama",120,30,"stop"),
        InferenceResult("y","local","Explicação de referência.","ollama",12,40,"stop")])
    before=b.send_command("/veiculo antes mundo fictício")
    assert before["status"]=="VEHICLE_BASELINE"
    after=b.send_command("/veiculo depois")
    assert after["status"]=="VEHICLE_READY"
    assert before["vehicle"]["plan_id"]==after["vehicle"]["plan_id"]
    assert after["task_budget"]["inference_calls_used"]==0
    assert b._budgeted_conversation.call_count==2
    assert after["moac"]["candidate_sources"]["MODEL_PLAN_UNVERIFIED"]>0
    assert after["moac"]["facts_promoted"]==0
    assert "Nexor" in b.send_command("/veiculo memoria")["reply"]
    b._active_workspace_chat="other"
    assert b.send_command("/veiculo depois")["status"]=="TARGET_REQUIRED"

def test_candidate_receipt_validation():
    p=parse_plan(json.dumps(sample()))
    good={"phase":"REALIZED","structural_verified":True,"plan":p.as_dict(),"plan_id":p.identity}
    rows,_=plan_candidates(good,"candidate:test")
    assert rows and all(r.source=="MODEL_PLAN_UNVERIFIED" for r in rows)
    good["plan_id"]="wrong"
    assert not plan_candidates(good,"candidate:test")[0]


def compact():
    p=sample()
    return {"t":p["title"],"s":[{"h":r["heading"],"c":[
        {"s":q["subject"],"n":"s" if q["number"]=="singular" else "p","p":q["predicate"],"o":q["object"]}
        for q in r["claims"]]} for r in p["sections"]]}

def test_compact_wire_and_specific_error():
    import pytest
    from moac_vehicle import PlanError,plan_schema
    q=compact()
    p=parse_plan(json.dumps(q))
    assert len(p.sections)==3
    assert sum(len(cs) for _,cs in p.sections)==6
    assert "O Nexor possui um Tavor." in realize(p)[0]
    assert plan_schema()["properties"]["s"]["maxItems"]==3
    with pytest.raises(PlanError,match="INVALID_JSON"):parse_plan("{")
    q["s"][0]["c"][0]["o"]="Texto. Outra frase."
    with pytest.raises(PlanError,match=r"FRAGMENT_SYNTAX em sections\[0\]\.claims\[0\]\.object"):
        parse_plan(json.dumps(q))

def test_plan_then_realization_before_baseline_and_failure_keeps_plan():
    from test_v97r22_production import make_bridge
    from inference_backend import InferenceTimeout
    b=make_bridge();b._active_workspace_chat="trial"
    b._budgeted_conversation=Mock(side_effect=[
        InferenceResult("x","local",json.dumps(compact()),"ollama",120,30,"stop"),
        InferenceTimeout("simulated"),
        InferenceResult("y","local","Referência do LLM.","ollama",12,40,"stop")])
    assert b.send_command("/veiculo")["status"]=="VEHICLE_STATUS"
    planned=b.send_command("/veiculo plano mundo fictício")
    assert planned["status"]=="VEHICLE_PLANNED"
    after=b.send_command("/veiculo depois")
    assert after["status"]=="VEHICLE_READY"
    assert after["task_budget"]["inference_calls_used"]==0
    assert "ainda sem baseline comparável" in after["reply"]
    failed=b.send_command("/veiculo comparar")
    assert "BASELINE: TIMEOUT" in failed["reply"] and "Plano válido preservado" in failed["reply"]
    assert b.send_command("/veiculo depois")["vehicle"]["plan_id"]==planned["vehicle"]["plan_id"]
    compared=b.send_command("/veiculo comparar")
    assert compared["status"]=="VEHICLE_BASELINE"
    assert compared["vehicle"]["plan_id"]==planned["vehicle"]["plan_id"]

def test_plan_failure_diagnostic_survives_without_valid_plan():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._active_workspace_chat="trial"
    b._budgeted_conversation=Mock(return_value=InferenceResult("x","local","{","ollama",100,30,"stop"))
    r=b.send_command("/veiculo plano teste")
    assert r["status"]=="UNAVAILABLE"
    assert "INVALID_JSON" in r["reply"] and "tokens 100" in r["reply"]
    assert "INVALID_JSON" in b.send_command("/veiculo status")["reply"]
    assert b.send_command("/veiculo depois")["status"]=="TARGET_REQUIRED"
    assert b._budgeted_conversation.call_count==1


def test_bad_real_plan_rejected_and_grouped_composition():
    import pytest
    from moac_vehicle import PlanError,literal_coverage
    q=sample()
    q["sections"][0]["heading"]="Cabeçalho 1"
    with pytest.raises(PlanError,match="PLACEHOLDER_HEADING"):parse_plan(json.dumps(q))
    q=sample();q["sections"][0]["claims"][0]["object"]="compartilham"
    with pytest.raises(PlanError,match="PART_IS_VERB"):parse_plan(json.dumps(q))
    q=sample();q["sections"][0]["claims"][1]["object"]="converte em impulsos elétricos"
    with pytest.raises(PlanError,match="FUNCTION_REQUIRES_INFINITIVE"):parse_plan(json.dumps(q))
    q={"title":"Estrutura","sections":[{"heading":"Componentes","claims":[
        {"subject":"A célula","number":"singular","predicate":"has_part","object":x,"connector":"none"}
        for x in ("membrana","núcleo","citoplasma")]}]}
    p=parse_plan(json.dumps(q));text,spans=realize(p)
    assert "A célula possui membrana, núcleo e citoplasma." in text
    assert verify_realization(p,text,spans) and len(spans)==3
    assert text[spans[1]["object_start"]:spans[1]["object_end"]]=="núcleo"
    assert literal_coverage(p,text)["literal_pairs"]==3

def test_public_memory_plan_and_realization_without_inference():
    from test_v97r22_production import make_bridge
    from moac_semantic import source_candidates
    b=make_bridge();b._active_workspace_chat="trial"
    source=[{"title":"Sinapse","url":"https://pt.wikipedia.org/?oldid=71101754",
             "extract":"Sinapses são zonas ativas de contato entre neurônios. Do ponto de vista anatômico e funcional, uma sinapse é composta por três grandes compartimentos: membrana da célula pré-sináptica, fenda sináptica e membrana pós-sináptica."}]
    rows,_=source_candidates(source,"candidate:test")
    assert len(rows)==4
    f=b._get_moac_focus()
    f.recall_candidates=Mock(return_value=rows)
    b._budgeted_conversation=Mock(side_effect=AssertionError("No inference"))
    plan=b.send_command("/veiculo recuperar sinapse")
    assert plan["status"]=="VEHICLE_PLANNED" and plan["task_budget"]["inference_calls_used"]==0
    after=b.send_command("/veiculo depois")
    assert after["status"]=="VEHICLE_READY" and after["task_budget"]["inference_calls_used"]==0
    assert "Sinapses são zonas ativas" in after["reply"]
    assert "fenda sináptica e membrana pós-sináptica" in after["reply"]
    assert "https://pt.wikipedia.org/?oldid=71101754" in after["reply"]
    assert after["vehicle"]["origin"]=="PUBLIC_SOURCE_UNVERIFIED"
    assert not plan_candidates(after["vehicle"],"candidate:test")[0]
    b._budgeted_conversation.assert_not_called()


def test_failed_recovery_cannot_realize_previous_topic():
    from test_v97r22_production import make_bridge
    from moac_semantic import source_candidates
    b=make_bridge();b._active_workspace_chat="trial"
    rows,_=source_candidates([{"title":"Sinapse","url":"https://pt.wikipedia.org/?oldid=71101754",
        "extract":"Sinapses são zonas ativas de contato entre neurônios."}],"candidate:test")
    f=b._get_moac_focus()
    f.recall_candidates=Mock(side_effect=[rows,()])
    b._budgeted_conversation=Mock(side_effect=AssertionError("No inference"))
    assert b.send_command("/veiculo recuperar sinapse")["status"]=="VEHICLE_PLANNED"
    failed=b.send_command("/veiculo recuperar macarrão")
    assert "NO_CONCEPT_CANDIDATES" in failed["reply"]
    assert "plano anterior não está mais ativo" in failed["reply"]
    assert b.send_command("/veiculo depois")["status"]=="TARGET_REQUIRED"

def test_literal_coverage_does_not_treat_rephrased_subject_as_missing_object():
    from moac_vehicle import literal_coverage
    p=parse_plan(json.dumps({"title":"Estrutura","sections":[{"heading":"Componentes","claims":[
        {"subject":"Uma sinapse","number":"singular","predicate":"has_part","object":"fenda sináptica","connector":"none"}]}]}))
    report=literal_coverage(p,"A sinapse possui fenda sináptica.")
    assert report["literal_pairs"]==0 and report["literal_objects"]==1
    assert report["semantic_verified"] is False


def test_incremental_preview_emits_only_complete_valid_sections():
    from moac_vehicle import IncrementalPlanPreview
    q=compact()
    raw=json.dumps(q,ensure_ascii=False)
    preview=IncrementalPlanPreview()
    deltas=[]
    first=None
    for i,ch in enumerate(raw):
        delta=preview.feed(ch)
        if delta:
            if first is None:first=i
            deltas.append(delta)
    assert first is not None and first<len(raw)-2
    assert len(deltas)==3
    assert "".join(deltas)==realize(parse_plan(raw))[0]
    assert preview.sections==3

def test_incremental_preview_does_not_publish_unfinished_invalid_or_unordered_sections():
    from moac_vehicle import IncrementalPlanPreview
    q=compact()
    p=IncrementalPlanPreview()
    first=json.dumps(q["s"][0],ensure_ascii=False)
    prefix='{"t":'+json.dumps(q["t"])+',"s":['
    assert p.feed(prefix+first[:-1])==""
    assert p.feed(first[-1:])==""
    assert p.feed(",") and p.sections==1
    q["s"][1]["h"]=q["s"][0]["h"]
    assert p.feed(json.dumps(q["s"][1])+",")==""
    assert p.sections==1
    assert IncrementalPlanPreview().feed(json.dumps({"s":compact()["s"],"t":"Outro"}))==""

def test_duplicate_json_keys_are_rejected_for_final_plan():
    import pytest
    from moac_vehicle import PlanError
    raw=json.dumps(compact())
    raw=raw.replace('{"t":', '{"t":"Título anterior","t":',1)
    with pytest.raises(PlanError,match="DUPLICATE_JSON_KEY"):
        parse_plan(raw)
