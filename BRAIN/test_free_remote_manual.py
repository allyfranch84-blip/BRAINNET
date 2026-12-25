"""Single-turn public remote manual path, fake transport; no account or network."""
import ast
import io
import json
from pathlib import Path
import threading
import time
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest
from adaptive_resource_controller import SharedTaskBudget, ExecutionLimits, BudgetExhausted
import inference_backend as backend

MODEL = backend.FREE_REMOTE_MODELS[0]
QUESTION = "Explique a diferença entre RAM e VRAM."

def budget():
    return SharedTaskBudget('fixture','FAST',time.monotonic()+60,threading.Event(),ExecutionLimits(8,8,3,1600))

def body(data):
    return io.BytesIO(json.dumps(data).encode())

def price(model=MODEL, prompt="0", completion="0", **other):
    return body({"data":{"id":model,"pricing":{"prompt":prompt,"completion":completion,**other}}})

def response(model=MODEL, cost=0, finish="stop", **other):
    return body({"model":model,"usage":{"cost":cost,"prompt_tokens":20,"completion_tokens":32,**other},
                 "choices":[{"finish_reason":finish,"message":{"content":"Resposta pública de teste."}}]})

@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture-secret")


def test_manual_single_turn_payload_and_receipt(key):
    transport=Mock(side_effect=[price(),response()])
    b=budget()
    command="/modelo gratuito enviar-publico "+MODEL+" :: "+QUESTION
    result=backend.free_remote_command(command,b,opener=transport)
    assert result["status"]=="FREE_REMOTE_RESPONSE"
    assert result["free_remote_receipt"]["cost_usd_reported"]==0
    assert result["semantic_learning_blocked"] and result["moac_diagnostic"]
    assert result["dispatched"] is False and result["facts_verified"] is False
    assert b.inference_calls_used==1
    get, post=[c.args[0] for c in transport.call_args_list]
    assert get.get_method()=="GET" and not get.has_header("Authorization")
    assert post.full_url=="https://openrouter.ai/api/v1/chat/completions"
    payload=json.loads(post.data)
    assert payload["model"]==MODEL
    assert payload["messages"][1]=={"role":"user","content":QUESTION}
    assert len(payload["messages"])==2 and "fixture-secret" not in str(payload)
    assert payload["provider"]=={"only":["nvidia"],"allow_fallbacks":False,
                                  "max_price":{"prompt":0,"completion":0,"request":0,"image":0}}
    assert "tools" not in payload and "models" not in payload
    assert payload["max_tokens"]==512
    assert all(c.kwargs["timeout"]<=35 for c in transport.call_args_list)


@pytest.mark.parametrize("command",["/modelo gratuito enviar "+MODEL+" :: "+QUESTION,
    "/modelo gratuito usar "+MODEL,"/modelo gratuito","/modelo gratuito enviar-publico modelo-pago :: "+QUESTION,
    "/modelo gratuito enviar-publico "+MODEL+" :: senha=segredo",
    "/modelo gratuito enviar-publico "+MODEL+" :: "])
def test_explicit_public_marker_and_allowlist_required(key,command):
    t=Mock(side_effect=AssertionError("no egress"))
    r=backend.free_remote_command(command,budget(),opener=t)
    assert r["status"] in ("FREE_REMOTE_EXPLICIT_REQUIRED","FREE_REMOTE_MODEL_REJECTED","FREE_REMOTE_INPUT_REJECTED")
    t.assert_not_called()


def test_missing_key_does_not_call_network(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY",raising=False)
    t=Mock()
    assert backend.free_remote_question(MODEL,QUESTION,budget(),opener=t)["status"]=="FREE_REMOTE_KEY_MISSING"
    t.assert_not_called()


@pytest.mark.parametrize("p",[("0.01","0"),("0","0.2"),("unknown","0"),(None,"0"),(False,"0")])
def test_nonzero_or_unknown_price_blocks_prompt(key,p):
    t=Mock(return_value=price(prompt=p[0],completion=p[1]))
    assert backend.free_remote_question(MODEL,QUESTION,budget(),opener=t)["status"]=="FREE_REMOTE_PRICE_UNCONFIRMED"
    assert t.call_count==1 and t.call_args.args[0].get_method()=="GET"


def test_model_and_extra_pricing_checked_before_prompt(key):
    for data in (price(model=MODEL.removesuffix(":free")),price(request="0.01")):
        t=Mock(return_value=data)
        assert backend.free_remote_question(MODEL,QUESTION,budget(),opener=t)["status"]=="FREE_REMOTE_PRICE_UNCONFIRMED"
        assert t.call_count==1


def test_catalog_reports_only_metadata_not_inference(key):
    t=Mock(side_effect=[price(),price(backend.FREE_REMOTE_MODELS[1])])
    r=backend.free_remote_command("/modelo gratuito listar",budget(),opener=t)
    assert r["status"]=="FREE_REMOTE_CATALOG"
    assert r["free_remote_catalog"]["key_configured"]
    assert all(x["inference"]=="NOT_TESTED" and x["status"]=="FREE_PRICE_CONFIRMED"
               for x in r["free_remote_catalog"]["models"])
    assert all(c.args[0].get_method()=="GET" for c in t.call_args_list)


@pytest.mark.parametrize("cost",[None,0.1,"unknown"])
def test_unknown_or_positive_cost_rejects_reply_and_no_fallback(key,cost):
    t=Mock(side_effect=[price(),response(cost=cost)])
    r=backend.free_remote_question(MODEL,QUESTION,budget(),opener=t)
    assert r["status"]=="FREE_REMOTE_COST_UNCONFIRMED" and "text" not in r
    assert t.call_count==2


def test_quota_no_retry(key):
    t=Mock(side_effect=[price(),HTTPError("https://openrouter.ai",429,"quota",{},None)])
    r=backend.free_remote_question(MODEL,QUESTION,budget(),opener=t)
    assert r["status"]=="FREE_REMOTE_QUOTA" and t.call_count==2


def test_cancellation_during_price_check_stops_before_send(key):
    b=budget()
    def cancel(*args,**kwargs):
        b.cancellation_event.set()
        return price()
    t=Mock(side_effect=cancel)
    with pytest.raises(BudgetExhausted):
        backend.free_remote_question(MODEL,QUESTION,b,opener=t)
    assert t.call_count==1


def test_real_ingress_is_explicit_first_and_no_automatic_learning():
    # AST checks exact production bridge ordering and scope. Pure transport
    # above exercises actual command dispatcher function with injected network.
    path=Path(__file__).with_name("BRAINNET.py")
    tree=ast.parse(path.read_text(encoding="utf-8"))
    ingress=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=="_send_command_observed")
    branches=[n for n in ast.walk(ingress) if isinstance(n,ast.If)
              and isinstance(n.test,ast.Name) and n.test.id=="free_remote_requested"]
    assert len(branches)>=1
    assert any("free_remote_command" in ast.unparse(n) and "FREE_REMOTE_SCOPE_REJECTED" in ast.unparse(n)
               for n in branches)
    assert any(isinstance(n,ast.If) and "not free_remote_requested" in ast.unparse(n.test)
               and "source_material" in ast.unparse(n) for n in ast.walk(ingress))
