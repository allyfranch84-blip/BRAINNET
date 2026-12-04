"""V3.3: unseen composition, no answer cache, network or model."""
from unittest.mock import Mock
from abstract_understanding import Relation
from moac_semantic import Candidate, canonical, SOURCE_ORIGIN
from moac_vehicle import expand_memory_plan, realize, verify_realization, explanation_topic, PlanError
import pytest


def candidate(subject,predicate,obj,source_id,scope="candidate:test"):
    surface="O "+subject
    verb={"is_a":"é","has_part":"possui"}[predicate]
    return Candidate(Relation(canonical(subject),predicate,canonical(obj),scope),
        surface,obj,SOURCE_ORIGIN,surface+" "+verb+" "+obj+".",
        "https://pt.wikipedia.org/?oldid="+str(source_id),subject)


def corpus():
    return {
        "nexor":(candidate("Nexor","is_a","um aparelho experimental",101),
                 candidate("Nexor","has_part","um Tavor",101)),
        "tavor":(candidate("Tavor","is_a","um regulador",102),
                 candidate("Tavor","has_part","um Virel",102)),
        "virel":(candidate("Virel","is_a","um sensor",103),
                 candidate("Virel","has_part","um Nexor",103)),
    }


def test_unseen_composition_and_bounded_cycles():
    data=corpus()
    recall=Mock(side_effect=lambda name:data.get(name,()))
    plan,refs,urls,meta=expand_memory_plan("nexor",data["nexor"],recall)
    text,spans=realize(plan)
    assert "O Nexor possui um Tavor." in text
    assert "O Tavor possui um Virel." in text
    assert "O Virel é um sensor." in text
    assert meta["related_concepts"]==2 and meta["identity_verified"] is False
    assert meta["lookups"]<=8
    assert set(urls)=={"https://pt.wikipedia.org/?oldid="+str(x) for x in (101,102,103)}
    assert len(refs)==len(spans) and verify_realization(plan,text,spans)
    assert all(c.args[0]!="nexor" for c in recall.call_args_list)


def test_depth_zero_and_missing_root_definition():
    data=corpus()
    recall=Mock(side_effect=AssertionError("no lookup"))
    plan,refs,urls,meta=expand_memory_plan("nexor",data["nexor"],recall,max_depth=0)
    assert meta["related_concepts"]==0 and len(refs)==2
    with pytest.raises(PlanError,match="DEFINITION_MISSING"):
        expand_memory_plan("nexor",data["nexor"][1:],recall)


def test_unrelated_and_model_candidates_not_admitted():
    data=corpus()
    untrusted=Candidate(Relation("tavor","is_a","um segredo","candidate:test"),
                        "O Tavor","um segredo")
    recall=Mock(return_value=(data["virel"][0],untrusted))
    plan,refs,urls,meta=expand_memory_plan("nexor",data["nexor"],recall)
    assert meta["related_concepts"]==0
    assert "segredo" not in realize(plan)[0]


@pytest.mark.parametrize("question", ["O que é um Nexor?", "O que é um nexor?", "Explique o NEXOR"])
def test_chat_expands_normal_question_without_inference(monkeypatch,question):
    from test_moac_chat_vehicle import setup_bridge
    b=setup_bridge(monkeypatch)
    data=corpus()
    def scoped(name,scope,*,include_origin):
        assert scope=="v2-chat" and include_origin
        return data.get(name,())
    b._get_moac_focus().recall_candidates=Mock(side_effect=scoped)
    b._readonly_research=Mock(side_effect=AssertionError("network"))
    b._budgeted_conversation=Mock(side_effect=AssertionError("LLM"))
    r=b.send_command(question)
    assert b._get_moac_focus().recall_candidates.call_args_list[0].args[0]=="nexor"
    assert r["status"]=="VEHICLE_READY"
    assert r["chat_vehicle"]["path"]=="VEHICLE_MEMORY_COMPOSED"
    assert r["chat_vehicle"]["concept_expansion"]["related_concepts"]==2
    assert r["task_budget"]["inference_calls_used"]==0
    assert "O Virel é um sensor." in r["reply"]


def test_explanation_intent_is_conservative():
    assert explanation_topic("Explique a fotossíntese")=="fotossíntese"
    assert explanation_topic("Como funciona o motor?") is None
    assert explanation_topic("Explique isso") is None
    assert explanation_topic("Explique como fazer macarrão") is None
