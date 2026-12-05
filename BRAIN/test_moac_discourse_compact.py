import json
import pytest
from moac_discourse import evidence_pack
from moac_discourse_compact import segments,parse,realize,DiscourseError

def pack():
    return evidence_pack([{"title":"Sistema A","url":"https://pt.wikipedia.org/?oldid=123",
        "extract":"A energia é transferida para uma unidade de trabalho. Uma segunda etapa altera o estado do material."}])

def group(op,a,b="",ea=0,eb=0):
    return {"op":op,"a":a,"b":b,"ea":ea,"eb":eb}

def fixture():
    return {"t":"Sistema A","s":[
        {"h":"Estrutura","p":"identity","g":[group("aggregate","Uma unidade recebe energia durante a operação","A unidade de trabalho contém componentes que interagem de modo controlado",1)]},
        {"h":"Mecanismo","p":"mechanism","g":[group("sequence","A primeira etapa transfere energia para a unidade","O material muda de estado em uma segunda etapa do ciclo",1,2),
            group("condition","A alimentação de energia for interrompida durante o ciclo","O mecanismo deixa de receber a energia necessária para operar")]}],"gaps":[]}

def test_exact_ids_and_local_repair():
    p=pack(); spans=segments(p)
    assert len(spans)==2
    for span in spans:
        assert span["text"]==p[0]["extract"][span["start"]:span["end"]]
    data=fixture()
    data["s"][1]["g"][0]["eb"]=36
    plan,receipt=parse(json.dumps(data),p,False)
    assert receipt["issues"]==[{"path":"s[1].g[0].eb","code":"UNLOCATED_REFERENCE","requested":36,"available":2}]
    assert receipt["complete"] is False
    assert plan["s"][1]["g"][0]["eb"]==0
    answer,words=realize(plan,p,receipt)
    assert "Em seguida," in answer and "Se a alimentação" in answer
    assert "[b:36]" not in answer and "Reparação local" in answer and words>0

def test_bad_group_does_not_discard_valid_groups():
    data=fixture();data["s"][1]["g"][0]["b"]="x"
    plan,receipt=parse(json.dumps(data),pack(),False)
    assert receipt["issues"][0]["path"]=="s[1].g[0]"
    assert len(plan["s"][1]["g"])==1
    assert not receipt["complete"]

@pytest.mark.parametrize("op,a,b,needle",[
    ("cause","A água perde energia térmica para o ambiente","A temperatura da água diminui","por isso, a temperatura"),
    ("contrast","O armazenamento volátil depende de alimentação elétrica","O armazenamento não volátil conserva dados sem energia","porém, o armazenamento"),
    ("sequence","O sangue alcança a região lesionada","As plaquetas participam da formação de um tampão","Em seguida, as plaquetas"),
    ("condition","A temperatura do material atingir o limiar previsto","O processo pode mudar de regime","Se a temperatura"),
    ("elaborate","O sistema utiliza transferência de energia","A transferência pode ocorrer por condução térmica","Mais especificamente, a transferência"),
])
def test_compiler_given_clauses_no_model(op,a,b,needle):
    # Fixtures isolate realization. Not a factual verification test.
    data={"t":"Experimento","s":[{"h":"Mecanismo","p":"mechanism","g":[group(op,a,b)]}],"gaps":[]}
    plan,receipt=parse(json.dumps(data),[],False)
    answer,_=realize(plan,[],receipt)
    assert needle in answer
    assert receipt["operator_counts"]=={op:1}
    assert not receipt["semantic_verified"]

def test_no_usable_group_rejected():
    data=fixture()
    for sec in data["s"]:sec["g"]=[group("single","x")]
    with pytest.raises(DiscourseError,match="NO_USABLE_GROUP"):
        parse(json.dumps(data),[],True)

def test_complete_structural_floor_not_truth():
    data=fixture()
    data["s"].append({"h":"Condições","p":"limits","g":[group("aggregate",
        "O funcionamento exige que as unidades permaneçam disponíveis durante a operação",
        "A avaliação do mecanismo depende das condições específicas em que o sistema opera")]})
    plan,receipt=parse(json.dumps(data),pack(),False)
    assert receipt["structural_floor_met"] and receipt["complete"]
    assert not receipt["semantic_verified"]


def test_interrupted_json_retains_complete_sections():
    data=fixture()
    first=json.dumps(data["s"][0],ensure_ascii=False)
    raw='{"t":"Sistema A","s":['+first+',{"h":"Mecanismo","p":"mechanism","g":['
    plan,receipt=parse(raw,pack(),True)
    assert len(plan["s"])==1
    assert receipt["issues"][0]=={"path":"plan","code":"PREFIX_RECOVERED"}
    assert not receipt["complete"]
    answer,_=realize(plan,pack(),receipt)
    assert "Estrutura" in answer and "Resposta parcial" in answer

def test_interrupted_without_complete_sections_rejected():
    with pytest.raises(DiscourseError,match="INVALID_JSON"):
        parse('{"t":"Sistema A","s":[{"h":"Estrutura"',[],True)
