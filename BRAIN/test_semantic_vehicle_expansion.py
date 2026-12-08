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
