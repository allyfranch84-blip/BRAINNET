"""Single-turn public remote manual path, fake transport; no account or network."""
import ast
import io
import json
import os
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

@pytest.fixture(autouse=True)
def isolated_vault(monkeypatch):
    # All transport contract tests are isolated from the runner account.
    monkeypatch.setattr(backend,'_windows_vault_adapter',lambda:None)
    for _,env,*_ in backend.API_KEY_PROVIDERS.values():monkeypatch.delenv(env,raising=False)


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


class FakeVault:
    CRED_TYPE_GENERIC=1
    CRED_PERSIST_LOCAL_MACHINE=2
    def __init__(self):self.rows={}
    def CredRead(self,target,kind,flags):
        if target not in self.rows:raise OSError(1168,'not found')
        return self.rows[target]
    def CredWrite(self,row,flags):
        assert flags==0 and row['Type']==1 and row['Persist']==2
        self.rows[row['TargetName']]={**row,'CredentialBlob':row['CredentialBlob'].encode('utf-16-le')}
    def CredDelete(self,target,kind,flags):
        if target not in self.rows:raise OSError(1168,'not found')
        del self.rows[target]


def test_vault_stores_independent_model_keys_and_only_returns_metadata(monkeypatch):
    vault=FakeVault()
    monkeypatch.setattr(backend,'_windows_vault_adapter',lambda:vault)
    first='fixture-super-key';second='fixture-ultra-key';shared='fixture-default-key'
    for slot,value in (('openrouter_super',first),('openrouter_ultra',second),('openrouter',shared)):
        r=backend._store_api_key(slot,value,vault)
        assert r['ok'] and r['stored'] and r['status']=='SAVED' and value not in repr(r)
        assert value not in repr(backend.api_key_vault_status(slot,adapter=vault))
    assert len(vault.rows)==3
    assert backend._free_remote_key(backend.FREE_REMOTE_MODELS[0])[1]==first
    assert backend._free_remote_key(backend.FREE_REMOTE_MODELS[1])[1]==second
    assert backend._delete_api_key('openrouter_super',vault)['status']=='REMOVED'
    assert backend._free_remote_key(backend.FREE_REMOTE_MODELS[0])[1]==shared
    assert backend._free_remote_key(backend.FREE_REMOTE_MODELS[1])[1]==second


def test_model_specific_keys_never_cross_or_fall_back_to_other_model(monkeypatch):
    vault=FakeVault();monkeypatch.setattr(backend,'_windows_vault_adapter',lambda:vault)
    assert backend._store_api_key('openrouter_ultra','fixture-ultra-only',vault)['ok']
    assert backend._free_remote_key(backend.FREE_REMOTE_MODELS[0])==('none',None)
    assert backend._free_remote_key(backend.FREE_REMOTE_MODELS[1])[1]=='fixture-ultra-only'
    transport=Mock()
    assert backend.free_remote_question(backend.FREE_REMOTE_MODELS[0],QUESTION,budget(),opener=transport)['status']=='FREE_REMOTE_KEY_MISSING'
    transport.assert_not_called()


def test_vault_key_only_used_for_selected_remote_bearer(monkeypatch):
    vault=FakeVault();monkeypatch.setattr(backend,'_windows_vault_adapter',lambda:vault)
    assert backend._store_api_key('openrouter_super','fixture-individual-key',vault)['ok']
    transport=Mock(side_effect=[price(),response()])
    r=backend.free_remote_question(MODEL,QUESTION,budget(),opener=transport)
    assert r['status']=='FREE_REMOTE_RESPONSE' and 'fixture-individual-key' not in repr(r)
    get,post=[c.args[0] for c in transport.call_args_list]
    assert not get.has_header('Authorization')
    assert post.get_header('Authorization')=='Bearer fixture-individual-key'
    assert b'fixture-individual-key' not in post.data


def test_vault_no_plaintext_fallback_and_rejected_provider():
    vault=FakeVault()
    assert not backend._store_api_key('openrouter_super','too short',vault)['ok']
    assert not backend._store_api_key('unregistered','fixture-secret',vault)['ok']
    assert not vault.rows
    assert backend._store_api_key('openrouter','fixture-secret')['status']=='VAULT_UNAVAILABLE'


def test_native_dialog_bridge_accepts_no_secret_parameter():
    path=Path(__file__).with_name('BRAINNET.py')
    tree=ast.parse(path.read_text(encoding='utf-8'))
    bridge=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='api_key_settings')
    assert [a.arg for a in bridge.args.args]==['self','action','provider']
    assert 'get_current_url' in ast.unparse(bridge)
    dialog=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_show_local_api_key_dialog')
    source=ast.unparse(dialog)
    assert 'UseSystemPasswordChar = True' in source and 'box.Clear()' in source
    assert '_store_api_key(provider, key)' in source
    assert 'send_command' not in source and 'print(' not in source


@pytest.mark.skipif(os.name!='nt',reason='Windows Credential Manager only')
def test_native_windows_credential_storage_roundtrip_ephemeral_target(monkeypatch):
    # Only an anonymous synthetic credential, in a random runner slot,
    # never an actual BrainNet/OpenRouter user's credential.
    import uuid,win32cred
    target='BRAINNET/CI/'+uuid.uuid4().hex
    monkeypatch.setitem(backend.API_KEY_PROVIDERS,'test_slot',(target,'BRAINNET_CI_VAULT_KEY','CI synthetic'))
    monkeypatch.delenv('BRAINNET_CI_VAULT_KEY',raising=False)
    fake='fixture-'+uuid.uuid4().hex
    try:
        r=backend._store_api_key('test_slot',fake,win32cred)
        assert r['ok'] and r['stored'],r.get('status')
        assert backend._read_api_key_vault('test_slot',win32cred)==('STORED',fake)
        assert fake not in repr(backend.api_key_vault_status('test_slot',adapter=win32cred))
        assert backend._delete_api_key('test_slot',win32cred)['status']=='REMOVED'
        assert backend._read_api_key_vault('test_slot',win32cred)==('MISSING',None)
    finally:backend._delete_api_key('test_slot',win32cred)
