import json
import pytest
from moac_discourse import (mechanism_request,explicit_depth,evidence_pack,parse,realize,DiscourseError)

@pytest.mark.parametrize("question,topic,detailed",[
    ("Explique detalhadamente como funciona um refrigerador","refrigerador",True),
    ("Como funciona uma bomba hidráulica?","bomba hidráulica",False),
    ("Como funciona um motor elétrico em detalhes?","motor elétrico",True),
    ("Me explique em detalhes como funciona a circulação sanguínea","circulação sanguínea",True),
])
def test_request(question,topic,detailed):
    assert mechanism_request(question)=={"topic":topic,"detailed":detailed}

@pytest.mark.parametrize("question",["Como faço um motor?", "Como funciona meu computador?",
    "Explique como funciona isso", "Abra o programa", "Como funciona um motor em três frases?",
    "Como funciona um motor e um compressor?"])
def test_not_independent_mechanism(question):
    assert mechanism_request(question) is None

def fixture_plan():
    # Synthetic fixture, not runtime teaching or a subject-specific rule.
    sections=[]
    for i,purpose in enumerate(("identity","components","mechanism","synthesis")):
        sentences=[{"text":f"Na unidade experimental {i}, a etapa {j} caracteriza uma condição distinta para analisar a sequência de operações sob condições controladas.",
                    "source":0,"evidence":""} for j in range(3)]
        sections.append({"heading":f"Aspecto {i}","purpose":purpose,"paragraphs":[sentences]})
    return {"title":"Sistema experimental","sections":sections,"gaps":[]}

def test_discourse_structure_and_distinct_propositions():
    plan=fixture_plan()
    data,receipt=parse(json.dumps(plan),[],True)
    assert receipt["propositions"]==12 and receipt["mechanism_propositions"]==3
    assert not receipt["semantic_verified"]
    answer=realize(data,[])
    assert answer.count("## ")==4 and "professor" in answer
    plan["sections"][0]["paragraphs"][0][1]=plan["sections"][0]["paragraphs"][0][0].copy()
    with pytest.raises(DiscourseError,match="REPEATED_PROPOSITION"):
        parse(json.dumps(plan),[],True)

def test_skeleton_not_complete():
    plan=fixture_plan()
    for sec in plan["sections"]:sec["paragraphs"]=[sec["paragraphs"][0][:1]]
    with pytest.raises(DiscourseError,match="INSUFFICIENT_DISCOURSE"):
        parse(json.dumps(plan),[],True)

def test_literal_evidence_and_provenance():
    pack=evidence_pack([{"title":"Sistema","url":"https://pt.wikipedia.org/?oldid=123",
                        "extract":"Trecho experimental de uma fonte pública sobre um sistema."}])
    assert len(pack)==1
    plan=fixture_plan()
    p=plan["sections"][0]["paragraphs"][0][0]
    p.update(source=1,evidence=pack[0]["extract"])
    data,receipt=parse(json.dumps(plan),pack,True)
    assert receipt["evidence_anchored"]==1 and receipt["teacher_complement"]==11
    assert pack[0]["url"] in realize(data,pack)
    p["evidence"]="Citação inventada para o teste."
    with pytest.raises(DiscourseError,match="UNLOCATED_EVIDENCE"):
        parse(json.dumps(plan),pack,True)

def test_depth_guard():
    assert explicit_depth("Explique detalhadamente a fotossíntese")
    assert not explicit_depth("O que é fotossíntese?")
