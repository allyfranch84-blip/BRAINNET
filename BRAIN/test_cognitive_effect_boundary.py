"""A literal target and active tab are not authorization to navigate."""
from conversation_router import needs_situated_context,self_model_query,conversation_prompt,add_reply_context
from situated_web_intent import effect_evidence,direct_relation_intent
import pytest

@pytest.mark.parametrize("q",["diga um numero qulquer","Escolha uma cor","Conte uma história","Sugira um título","Dê um exemplo de fruta"])
def test_dialogue_does_not_inherit_browser_intent(q):
    assert not needs_situated_context(q)
    for action in ("navigate","search","navigate_search","follow_link","compose_text","interact_control"):
        assert not effect_evidence(q,action)

@pytest.mark.parametrize("q,action",[("entre no chat gpt","navigate"),("bote no chat gpt","navigate"),
    ("no google pesquise aves","search"),("click no primeiro link","follow_link"),
    ("no Paint clique no pincel","interact_control"),("coloque o mouse no campo","move_to_control")])
def test_positive_evidence_is_not_a_target_or_a_plan(q,action):
    assert needs_situated_context(q)
    assert effect_evidence(q,action)

def test_action_mismatch_and_negative():
    assert not effect_evidence("clique no primeiro link","navigate")
    assert not effect_evidence("não abra o Google","navigate")
    assert not effect_evidence("como abrir o Google?","navigate")
    assert direct_relation_intent("click no primeiro link")["rank"]==1

def test_introspection_and_prompt_boundary():
    assert self_model_query("que modelo é você?")
    assert self_model_query("qual modelo está ativo?")
    assert not self_model_query("qual modelo de carro você recomenda?")
    q="Diga uma cor"
    p=add_reply_context(conversation_prompt(q,[]),settings={"model":"qwen2.5:1.5b","automatic":False,"hwnd":123})
    assert "qwen2.5:1.5b" in p and "hwnd" not in p and "123" not in p
    assert p.endswith('"Diga uma cor"\nResposta:')
