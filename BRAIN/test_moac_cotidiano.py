"""Regression for ordinary chat and explicit internal observation/search."""
from unittest.mock import Mock
import pytest
from conversation_router import local_conversation,clearly_conversational
from internal_browser import compound_search_intent,search_url
from browser_context_read import visible_read_intent,observed_reply
from inference_backend import InferenceResult
from test_moac_chat_vehicle import setup_bridge

@pytest.mark.parametrize("question,skill",[
    ("qual o seu nome?","identity"),("Quem é você?","identity"),
    ("escolha um numero aleatorio","random_integer")])
def test_local_skill(question,skill):
    r=local_conversation(question,randint=lambda a,b:a)
    assert r["local_conversation"]["skill"]==skill
    assert not r["dispatched"]

def test_number_bounds_and_no_partial_actions():
    assert "7" in local_conversation("Sorteie um número aleatório entre 7 e 9",randint=lambda a,b:a)["reply"]
    assert local_conversation("oi e abra o navegador") is None
    assert local_conversation("escolha um numero aleatorio e clique no link") is None
    assert not clearly_conversational("abra o google e pesquise chat gpt")
    assert clearly_conversational("se você fosse uma planta qual planta seria?")
    assert not clearly_conversational("o que está no navegador interno?")

@pytest.mark.parametrize("question,scoped",[
    ("abra o google e pesquise chat gpt",False),
    ("no navegador interno abra o google e pesquise chat gpt",True),
    ("abra o google e pesquise chat gpt no navegador interno",True)])
def test_composed_search(question,scoped):
    assert compound_search_intent(question)==("google","chat gpt",scoped)
    assert "q=chat+gpt" in search_url("google","chat gpt")

def test_reject_unknown_and_compound_actions():
    for s in ("abra o aplicativo e pesquise x","abra o google e pesquise x e clique no primeiro link",
              "abra o google e pesquise minha senha","abra o google e pesquise x no navegador externo"):
        assert compound_search_intent(s) is None

def test_browser_read_literal_and_bounded():
    assert visible_read_intent("o que está no navegador interno?")
    assert not visible_read_intent("como funciona o navegador interno?")
    assert "Título observado" in observed_reply({"blocks":[{"text":"Título observado"}]})

def test_live_dispatch_contract(monkeypatch):
    b=setup_bridge(monkeypatch)
    b._situated_web_request=Mock(side_effect=AssertionError("no situated interpretation"))
    b._translate_desktop_goal=Mock(side_effect=AssertionError("no desktop grounding"))
    b._budgeted_conversation=Mock(side_effect=AssertionError("no model"))
    for q in ("qual o seu nome?","escolha um numero aleatorio"):
        r=b.send_command(q)
        assert r["status"]=="CONVERSATION"
        assert r["task_budget"]["inference_calls_used"]==0
    b._contextual_site_navigation=Mock(return_value={"status":"BROWSER_REQUESTED","reply":"Solicitado","logs":[]})
    r=b.send_command("no navegador interno abra o google e pesquise chat gpt")
    assert r["compound_search"]["query"]=="chat gpt"
    assert b._contextual_site_navigation.call_count==1
    b._read_contextual_browser=Mock(return_value={"status":"OBSERVED","reply":"Amostra observada","logs":[]})
    r=b.send_command("o que está no navegador interno?")
    assert r["reply"]=="Amostra observada"
    assert b._read_contextual_browser.call_args.kwargs["extractive_only"]

def test_chat_independent_of_motor_toggle(monkeypatch):
    b=setup_bridge(monkeypatch)
    monkeypatch.delenv("BRAINNET_MOTOR_SEMANTIC",raising=False)
    b._situated_web_request=Mock(side_effect=AssertionError("no situated interpretation"))
    b._translate_desktop_goal=Mock(side_effect=AssertionError("no desktop grounding"))
    b._budgeted_conversation=Mock(return_value=InferenceResult("x","local","Eu escolheria uma árvore.", "ollama",12,30,"stop"))
    r=b.send_command("se você fosse uma planta qual planta seria?")
    assert r["status"]=="CONVERSATION"
    assert b._budgeted_conversation.call_count==1
    assert r["chat_vehicle"]["path"]=="LLM_FALLBACK"

def test_greetings_use_neural_chat_without_motor_or_fixed_answer(monkeypatch):
    b=setup_bridge(monkeypatch)
    b._situated_web_request=Mock(side_effect=AssertionError("no situated interpretation"))
    b._translate_desktop_goal=Mock(side_effect=AssertionError("no desktop grounding"))
    b._budgeted_conversation=Mock(side_effect=[
        InferenceResult("x","local","Oi, como vai?", "ollama",10,30,"stop"),
        InferenceResult("y","local","Olá de novo!", "ollama",10,30,"stop")])
    first=b.send_command("oi")
    second=b.send_command("olá")
    assert first["reply"]=="Oi, como vai?"
    assert second["reply"]=="Olá de novo!"
    assert first["status"]==second["status"]=="CONVERSATION"
    assert not first["dispatched"] and not second["dispatched"]
    assert b._budgeted_conversation.call_count==2
    for call in b._budgeted_conversation.call_args_list:
        assert call.kwargs["vehicle_stage"]=="chat_direct"
