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


@pytest.fixture
def cloud_vault(monkeypatch,tmp_path):
    path=tmp_path/'localappdata'/'BRAINNET'/'cloud_specialists_v1.json'
    monkeypatch.setattr(backend,'_cloud_catalog_path',lambda:path)
    vault=FakeVault()
    monkeypatch.setattr(backend,'_windows_vault_adapter',lambda:vault)
    return path,vault

def cloud_profile(model,role='general',instructions='',paid=False,prompt_cap=0,completion_cap=0):
    return dict(model=model,role=role,instructions=instructions,paid=paid,prompt_cap=prompt_cap,completion_cap=completion_cap)

def register_cloud(model,role='general',**kw):
    r=backend.cloud_specialist_catalog('save',cloud_profile(model,role,**kw))
    assert r['ok'],r
    slot=next(row['slot'] for row in r['models'] if row['model']==model)
    assert backend._store_api_key(slot,'fixture-key-'+role)['ok']
    return slot

def test_dynamic_catalog_and_individual_vault(cloud_vault):
    path,vault=cloud_vault
    a=register_cloud('example/alpha:free','thinking',instructions='Faça um plano.')
    b=register_cloud('example/beta:free','action',instructions='Indique o efeito.')
    assert a!=b and len(vault.rows)==2
    assert 'fixture-key-' not in path.read_text(encoding='utf-8')
    assert backend._api_key_material(a)[2]=='fixture-key-thinking'
    assert backend._api_key_material(b)[2]=='fixture-key-action'
    rows=backend.cloud_specialist_catalog()['models']
    assert next(r for r in rows if r['model']=='example/alpha:free')['instructions']=='Faça um plano.'
    assert all('fixture-key-' not in str(r) for r in rows)
    assert backend._delete_api_key(a)['status']=='REMOVED'
    assert backend._api_key_material(b)[2]=='fixture-key-action'

def test_cloud_profile_prevents_secret_fields_and_invalid_model(cloud_vault):
    for p in (dict(cloud_profile('example/a'),api_key='fixture-secret'),
              cloud_profile('https://example.invalid/x'),cloud_profile('example/a',instructions='api_key: 12345678'),
              cloud_profile('example/a',paid=False,prompt_cap=2)):
        assert not backend.cloud_specialist_catalog('save',p)['ok']
    assert not cloud_vault[0].exists()

def test_parallel_cloud_specialists_actual_concurrent_transport(cloud_vault):
    models=['example/alpha:free','example/beta:free','example/gamma:free']
    roles=['thinking','action','review']
    for model,role in zip(models,roles):register_cloud(model,role,instructions='Instruções '+role)
    barrier=threading.Barrier(3,timeout=5)
    sent=[];lock=threading.Lock()
    def transport(req,timeout):
        if req.get_method()=='GET':
            return price(req.full_url.split('/model/',1)[1])
        payload=json.loads(req.data);model=payload['model'];role=roles[models.index(model)]
        assert req.get_header('Authorization')=='Bearer fixture-key-'+role
        assert len(payload['messages'])==2 and 'Instruções '+role in payload['messages'][0]['content']
        assert payload['provider']['max_price']==dict(prompt=0,completion=0,request=0,image=0)
        assert 'tools' not in payload and 'fixture-key' not in str(payload)
        with lock:sent.append(model)
        barrier.wait()
        return response(model)
    jobs=[{'model':m,'task':'Subtarefa '+r,'image':None} for m,r in zip(models,roles)]
    r=backend.cloud_specialist_batch('Objetivo público',jobs,True,False,opener=transport)
    assert r['ok'] and len(sent)==3 and len(r['results'])==3
    assert all(x['status']=='RESPONSE' and x['cost_usd_reported']==0 for x in r['results'])
    assert r['dispatched'] is False and r['goal_verified'] is False and r['semantic_learning_blocked']

def test_cloud_paid_consent_and_rate_check(cloud_vault):
    model='example/paid'
    register_cloud(model,paid=True,prompt_cap=1,completion_cap=2)
    jobs=[{'model':model,'task':'Planeje um exemplo público.','image':None}]
    t=Mock()
    assert backend.cloud_specialist_batch('Objetivo',jobs,False,True,opener=t)['status']=='PUBLIC_CONFIRMATION_REQUIRED'
    assert backend.cloud_specialist_batch('Objetivo',jobs,True,False,opener=t)['status']=='PAID_CONFIRMATION_REQUIRED'
    t.assert_not_called()
    t=Mock(return_value=price(model,prompt='0.000002',completion='0.000001'))
    r=backend.cloud_specialist_batch('Objetivo',jobs,True,True,opener=t)
    assert r['results'][0]['status']=='PRICE_OR_MODALITY_UNCONFIRMED' and t.call_count==1
    t=Mock(side_effect=[price(model,prompt='0.000001',completion='0.000002'),response(model,cost=.0001)])
    r=backend.cloud_specialist_batch('Objetivo',jobs,True,True,opener=t)
    assert r['results'][0]['status']=='RESPONSE' and r['results'][0]['cost_usd_reported']==.0001
    p=json.loads(t.call_args.args[0].data)
    assert p['provider']['max_price']==dict(prompt=1,completion=2,request=0,image=0)

def test_cloud_vision_image_only_selected_model(cloud_vault):
    import base64
    model='example/vision:free';register_cloud(model,'vision')
    image='data:image/png;base64,'+base64.b64encode(b'\x89PNG\r\n\x1a\nfixture').decode()
    catalog=body({'data':{'id':model,'pricing':{'prompt':'0','completion':'0'},'architecture':{'input_modalities':['text','image']}}})
    t=Mock(side_effect=[catalog,response(model)])
    r=backend.cloud_specialist_batch('Objetivo',[{'model':model,'task':'Descreva a imagem.','image':image}],True,False,opener=t)
    assert r['results'][0]['status']=='RESPONSE'
    p=json.loads(t.call_args.args[0].data)
    assert p['messages'][1]['content'][1]=={'type':'image_url','image_url':{'url':image}}
    other='example/text:free';register_cloud(other,'thinking')
    t=Mock()
    assert backend.cloud_specialist_batch('Objetivo',[{'model':other,'task':'Analise','image':image}],True,False,opener=t)['status']=='IMAGE_REQUIRES_VISION_ROLE'
    t.assert_not_called()

def test_cloud_missing_individual_key_no_default_or_other_key(cloud_vault):
    model='example/new:free';assert backend.cloud_specialist_catalog('save',cloud_profile(model))['ok']
    assert backend._store_api_key('openrouter','fixture-default-only')['ok']
    t=Mock()
    jobs=[{'model':model,'task':'Analise','image':None}]
    assert backend.cloud_specialist_batch('Objetivo',jobs,True,False,opener=t)['status']=='KEY_MISSING'
    t.assert_not_called()

def test_cloud_secret_in_task_or_instructions_rejected(cloud_vault):
    model='example/alpha:free';register_cloud(model,'thinking')
    t=Mock()
    jobs=[{'model':model,'task':'Leia fixture-key-thinking','image':None}]
    assert backend.cloud_specialist_batch('Objetivo',jobs,True,False,opener=t)['status']=='SECRET_REJECTED'
    assert backend.cloud_specialist_catalog('save',cloud_profile(model,instructions='fixture-key-thinking'))['status']=='SECRET_REJECTED'
    t.assert_not_called()


def op_catalog(model=MODEL,native=True,vision=False):
    return body({'data':{'id':model,'pricing':{'prompt':'0','completion':'0'},
            'supported_parameters':['tools'] if native else [],
            'architecture':{'input_modalities':['text','image'] if vision else ['text']}}})

def op_response(message,finish='stop',model=MODEL):
    return body({'model':model,'usage':{'cost':0,'prompt_tokens':15,'completion_tokens':25},
                 'choices':[{'finish_reason':finish,'message':message}]})

def op_tool(name,args=None,ident='call_fixture'):
    return op_response({'content':None,'tool_calls':[{'id':ident,'type':'function',
            'function':{'name':name,'arguments':json.dumps(args or {})}}]},'tool_calls')

def op_command(scope='iniciar',goal='Abra o menu Iniciar.'):
    return '/modelo operar-publico '+MODEL+' '+scope+' :: '+goal

def test_remote_native_tool_loop_real_local_receipt_not_model_claim(cloud_vault):
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    transport=Mock(side_effect=[op_catalog(),op_tool('inspect_start_menu'),op_tool('open_start_menu',ident='call_2'),
                                op_response({'content':'O menu está aberto.'})])
    execute=Mock(side_effect=[{'status':'OBSERVED','start_open':False,'dispatched':False},
                              {'status':'EFFECT_VERIFIED','goal_verified':True,'dispatched':True,'private_window':'do not send'}])
    r=backend.cloud_operational_command(op_command(),budget(),execute,opener=transport)
    assert r['goal_verified'] and r['status']=='EFFECT_VERIFIED' and r['dispatched']
    assert [c.args[1] for c in execute.call_args_list]==['inspect_start_menu','open_start_menu']
    final=json.loads(transport.call_args.args[0].data)
    assert final['tool_choice']=='none'
    assert 'EFFECT_VERIFIED' in str(final['messages']) and 'private_window' not in str(final)
    assert 'fixture-super-key' not in str(final) and r['semantic_learning_blocked']

def test_remote_json_decoder_for_no_native_tools(cloud_vault):
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    transport=Mock(side_effect=[op_catalog(native=False),
        op_response({'content':'{"tool":"open_start_menu","arguments":{}}'}),
        op_response({'content':'{"tool":"final","arguments":{"text":"Aberto."}}'})])
    execute=Mock(return_value={'status':'EFFECT_VERIFIED','goal_verified':True,'dispatched':True})
    r=backend.cloud_operational_command(op_command(),budget(),execute,opener=transport)
    assert r['status']=='EFFECT_VERIFIED';execute.assert_called_once()
    assert 'tools' not in json.loads(transport.call_args.args[0].data)

def test_remote_tool_scope_no_arbitrary_action_or_claim(cloud_vault):
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    for reply in [op_tool('open_application'),op_tool('open_start_menu',{'command':'evil'}),
                  op_response({'content':'Abri o menu.'})]:
        transport=Mock(side_effect=[op_catalog(),reply])
        execute=Mock()
        r=backend.cloud_operational_command(op_command(),budget(),execute,opener=transport)
        assert not r['goal_verified'] and not r['dispatched']
        execute.assert_not_called()

def test_remote_effect_not_repeated_after_uncertain_receipt(cloud_vault):
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    transport=Mock(side_effect=[op_catalog(),op_tool('open_start_menu'),op_tool('open_start_menu',ident='repeat')])
    execute=Mock(return_value={'status':'GOAL_UNVERIFIED','dispatched':True})
    r=backend.cloud_operational_command(op_command(),budget(),execute,opener=transport)
    assert not r['goal_verified'] and r['dispatched'] is True
    execute.assert_called_once()

def test_remote_single_public_visual_frame_and_no_other_private_data(cloud_vault):
    import base64
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    image='data:image/jpeg;base64,'+base64.b64encode(b'\xff\xd8\xfffixture').decode()
    transport=Mock(side_effect=[op_catalog(vision=True),op_response({'content':'Vejo uma interface.'})])
    execute=Mock(return_value={'status':'OBSERVED','code':'MONITOR_FRAME_CAPTURED','image':image,'dispatched':False,
                              'frame_metadata':{'sent_width':1024,'sent_height':576,'jpeg_bytes':10},
                              'private_title':'secret-title'})
    r=backend.cloud_operational_command(op_command('monitor1','Descreva o monitor público.'),budget(),execute,opener=transport)
    assert r['status']=='OBSERVED' and not r['goal_verified'] and not r['dispatched']
    assert r['cloud_protocol']=='DIRECT_MULTIMODAL' and r['cloud_phase']=='IMAGE_INFERENCE'
    assert transport.call_count==2
    final=json.loads(transport.call_args.args[0].data)
    assert len(final['messages'])==2 and 'tools' not in final
    assert final['messages'][1]['content'][1]['image_url']['url']==image
    assert 'secret-title' not in str(final) and image not in str(r)
    assert r['cloud_tool_receipts'][0]['frame_metadata']['sent_width']==1024
    execute.assert_called_once()

def test_remote_visual_requires_explicit_scope_and_model_modalities(cloud_vault):
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    execute=Mock();transport=Mock(return_value=op_catalog(vision=False))
    r=backend.cloud_operational_command(op_command('monitor2'),budget(),execute,opener=transport)
    assert r['status']=='CLOUD_MODALITY_REJECTED'
    execute.assert_not_called();assert transport.call_count==1
    transport=Mock()
    assert backend.cloud_operational_command('/modelo operar-publico '+MODEL+' :: observe',budget(),execute,opener=transport)['status']=='CLOUD_SCOPE_REQUIRED'
    transport.assert_not_called()

def test_cloud_tool_bridge_has_explicit_authority_and_no_arbitrary_command_dispatch():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    adapter=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_cloud_local_tool')
    src=ast.unparse(adapter)
    assert 'current_authorization()' in src and 'current_task_budget.get()' in src
    assert '_open_native_start_menu(budget)' in src and 'open_application(scope' in src
    assert 'self.send_command(' not in src and 'eval(' not in src and 'exec(' not in src


def test_cloud_404_privacy_diagnosis_no_automatic_relaxation(cloud_vault):
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    error=HTTPError('https://openrouter.ai/api/v1/chat/completions',404,'not found',None,
                    body({'error':{'message':'No endpoints matching your data policy. private fixture-secret'}}))
    t=Mock(side_effect=[op_catalog(),error]);execute=Mock()
    r=backend.cloud_operational_command(op_command(),budget(),execute,opener=t)
    assert r['status']=='HTTP_404_DATA_POLICY' and r['cloud_phase']=='INFERENCE_BEFORE_TOOL'
    assert 'operar-publico-coleta' in r['reply'] and 'private fixture-secret' not in str(r)
    assert t.call_count==2 and json.loads(t.call_args.args[0].data)['provider']['data_collection']=='deny'
    execute.assert_not_called()

def test_explicit_collection_uses_json_compatible_public_trial(cloud_vault):
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    t=Mock(side_effect=[op_catalog(native=True),
        op_response({'content':'{"tool":"open_start_menu","arguments":{}}'}),
        op_response({'content':'{"tool":"final","arguments":{"text":"Aberto."}}'})])
    execute=Mock(return_value={'status':'EFFECT_VERIFIED','goal_verified':True,'dispatched':True})
    r=backend.cloud_operational_command(op_command().replace('operar-publico','operar-publico-coleta'),budget(),execute,opener=t)
    assert r['goal_verified'] and r['cloud_protocol']=='STRICT_JSON' and r['cloud_collection_allowed']
    assert [json.loads(c.args[0].data)['provider']['data_collection'] for c in t.call_args_list[1:]]==['allow','allow']
    first=json.loads(t.call_args_list[1].args[0].data)
    assert 'tools' not in first and 'open_start_menu' in first['messages'][0]['content']
    assert 'Windows' in first['messages'][0]['content']
    execute.assert_called_once()

def test_cloud_collection_team_requires_explicit_true(cloud_vault):
    model='example/alpha:free';register_cloud(model,'thinking')
    jobs=[{'model':model,'task':'Analise dados publicos','image':None}]
    for consent,expected in ((False,'deny'),('true','deny'),(True,'allow')):
        t=Mock(side_effect=[price(model),response(model)])
        assert backend.cloud_specialist_batch('Objetivo',jobs,True,False,consent,opener=t)['ok']
        assert json.loads(t.call_args.args[0].data)['provider']['data_collection']==expected


def test_single_visual_http503_preserves_capture_evidence_no_retry(cloud_vault):
    import base64
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    image='data:image/jpeg;base64,'+base64.b64encode(b'\xff\xd8\xfffixture').decode()
    error=HTTPError('https://openrouter.ai/api/v1/chat/completions',503,'unavailable',None,
                    body({'error':{'message':'Provider overloaded: private raw fixture'}}))
    transport=Mock(side_effect=[op_catalog(vision=True),error])
    execute=Mock(return_value={'status':'OBSERVED','image':image,'dispatched':False,
                              'frame_metadata':{'sent_width':1024,'sent_height':576,'jpeg_bytes':10,'luma_range':220}})
    cmd=op_command('monitor2','Descreva a tela pública.').replace('operar-publico','operar-publico-coleta')
    r=backend.cloud_operational_command(cmd,budget(),execute,opener=transport)
    assert r['status']=='CLOUD_VISUAL_REMOTE_UNCONFIRMED'
    assert r['cloud_tool_receipts'][0]['status']=='OBSERVED' and not r['goal_verified']
    assert 'HTTP_503_PROVIDER_CAPACITY' in r['reply'] and 'private raw fixture' not in str(r)
    assert '1024 × 576' in r['reply']
    execute.assert_called_once();assert transport.call_count==2
    payload=json.loads(transport.call_args.args[0].data)
    assert payload['provider']['data_collection']=='allow'
    assert payload['provider']['max_price']==dict(prompt=0,completion=0,request=0,image=0)
    assert 'tools' not in payload

def test_invalid_visual_frame_never_sent(cloud_vault):
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    transport=Mock(return_value=op_catalog(vision=True))
    execute=Mock(return_value={'status':'OBSERVED','image':'not valid','dispatched':False})
    r=backend.cloud_operational_command(op_command('monitor1'),budget(),execute,opener=transport)
    assert r['status']=='CLOUD_CAPTURE_INVALID'
    assert transport.call_count==1


def test_synthetic_vision_control_verifies_known_colors_without_desktop(cloud_vault):
    import base64
    assert backend._store_api_key('openrouter_super','fixture-super-key')['ok']
    image='data:image/jpeg;base64,'+base64.b64encode(b'\xff\xd8\xfffixture').decode()
    transport=Mock(side_effect=[op_catalog(vision=True),op_response({'content':'{"left":"blue","right":"green"}'})])
    execute=Mock(return_value={'status':'OBSERVED','image':image,'dispatched':False,
                              'expected':{'left':'blue','right':'green'}})
    cmd=op_command('teste-visao','Teste a percepção.').replace('operar-publico','operar-publico-coleta')
    r=backend.cloud_operational_command(cmd,budget(),execute,opener=transport)
    assert r['status']=='CLOUD_VISUAL_FIXTURE_VERIFIED' and r['synthetic_fixture_match'] is True
    assert r['goal_verified'] is False and r['cloud_tool_receipts'][0]['status']=='SYNTHETIC'
    assert execute.call_args.args[1]=='observe_visual_fixture' and transport.call_count==2
    payload=json.loads(transport.call_args.args[0].data)
    assert '"left": "blue"' not in str(payload) and 'expected' not in str(payload)


# Decider uses /decisions, not a chat completion.
def decider_catalog(prompt='0'):
    return body({'data':[{'id':backend.DECIDER_MODEL,'pricing':{'prompt':prompt,'completion':'0'}}]})

def decider_fixture(cap='open_start_menu',strategy='direct_native',confidence=.94):
    from intent_translation import CAPABILITIES,DECIDER_PLANS
    def choice(selected,labels):
        return {'type':'choice','choice':selected,'probabilities':{k:confidence if k==selected else (1-confidence)/(len(labels)-1) for k in labels}}
    return {'status':'RESPONSE','code':'DECIDER_RESPONSE','model':backend.DECIDER_MODEL,
            'answers':{'capability':choice(cap,CAPABILITIES),'plan':choice(strategy,DECIDER_PLANS),
                       'target':{'type':'extract_text','value':'menu iniciar','confidence':.99}}}

def decider_response(cost=0,**other):
    return body({'model':backend.DECIDER_MODEL,'provider':'Perplexity',
        'usage':{'cost':cost,'input_tokens':250,'output_tokens':20},'answers':decider_fixture()['answers'],**other})

def test_decider_public_transport_exact_model_zero_cost_and_no_history(key,tmp_path,monkeypatch):
    from intent_translation import decider_questions
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    t=Mock(side_effect=[decider_catalog(),decider_response()])
    r=backend.decider_public_request('abra o menu iniciar',budget(),decider_questions(),opener=t)
    assert r['status']=='RESPONSE' and r['cost_usd_reported']==0
    get,post=[c.args[0] for c in t.call_args_list]
    assert get.full_url.endswith('/models?output_modalities=decisions') and not get.has_header('Authorization')
    assert post.full_url.endswith('/decisions')
    payload=json.loads(post.data)
    assert set(payload)=={'model','state','questions','provider'}
    assert payload['state']=='abra o menu iniciar' and 'fixture-secret' not in str(payload)
    assert payload['provider']=={'only':['perplexity'],'allow_fallbacks':False,'data_collection':'deny',
                                  'max_price':{'prompt':0,'completion':0,'request':0,'image':0}}
    assert payload['questions']['capability']['type']=='choice' and payload['questions']['target']['type']=='extract_text'

def test_decider_refuses_credential_paid_model_or_unknown_cost(key,tmp_path,monkeypatch):
    from intent_translation import decider_questions
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    t=Mock()
    assert backend.decider_public_request('fixture-secret',budget(),decider_questions(),opener=t)['code']=='DECIDER_INPUT_REJECTED'
    t.assert_not_called()
    t=Mock(return_value=decider_catalog('0.001'))
    assert backend.decider_public_request(QUESTION,budget(),decider_questions(),opener=t)['code']=='DECIDER_PRICE_UNCONFIRMED'
    assert t.call_count==1
    t=Mock(side_effect=[decider_catalog(),decider_response(cost=.01)])
    assert backend.decider_public_request(QUESTION,budget(),decider_questions(),opener=t)['code']=='DECIDER_COST_UNCONFIRMED'
    assert t.call_count==2

def test_decider_distribution_and_guard_are_independent():
    from intent_translation import decider_translate
    question='clique no botão para abrir o menu iniciar'
    decision,receipt=decider_translate(question,budget(),request=lambda *_:decider_fixture())
    assert decision['effect']=='open_start_menu' and receipt['strategy']=='direct_native'
    assert receipt['confidence']==.94 and receipt['plan_steps']
    assert not receipt['action_authorized']
    for fixture in (decider_fixture(confidence=.45),decider_fixture(strategy='respond')):
        assert decider_translate(question,budget(),request=lambda *_:fixture)[0] is None
    assert decider_translate('não clique no menu iniciar',budget(),request=lambda *_:decider_fixture())[0] is None

def test_decider_uses_existing_consumer_and_reloads_verified_structure(tmp_path):
    from experience_journal import ExperienceJournal
    from browser_task_plan import decider_public_turn
    from types import SimpleNamespace
    from uuid import uuid4
    b=SimpleNamespace(_active_workspace_chat='fixture',_push_event=Mock())
    b._open_native_start_menu=Mock(return_value={'status':'EFFECT_VERIFIED','reply':'fixture',
        'operational_route':'NATIVE_START_MENU','activation_method':'hotkey','dispatched':True,'goal_verified':True})
    request=Mock(side_effect=lambda *_:decider_fixture())
    specialist=Mock();answer=Mock()
    def run():
        task=SharedTaskBudget(uuid4().hex,'FAST',time.monotonic()+60,threading.Event(),ExecutionLimits(8,8,3,1600))
        return decider_public_turn(b,'abra o menu iniciar',task,None,answer=answer,specialist=specialist,
            request=request,journal_factory=lambda:ExperienceJournal(tmp_path))
    r=run()
    assert r['decider_memory']=='VERIFIED_EXPERIENCE_SAVED' and r['decider_decision']['source']=='CLOUD'
    for _ in range(3):r=run()
    assert r['decider_decision']['source']=='LOCAL_MEMORY' and request.call_count==1
    assert b._open_native_start_menu.call_count==4 and not r['decider_decision']['action_authorized']
    specialist.assert_not_called();answer.assert_not_called()
    # A new failure retires the candidate and cannot be silently replayed.
    b._open_native_start_menu.return_value={'status':'GOAL_UNVERIFIED','reply':'fixture','dispatched':True,'goal_verified':False}
    r=run()
    assert r['decider_memory']=='DECISION_LOGGED_NOT_LEARNED'
    old=request.call_count
    r=run()
    assert request.call_count==old+1 and r['decider_decision']['source']=='CLOUD'

def test_decider_abstention_or_scope_change_no_dispatch(tmp_path):
    from browser_task_plan import decider_public_turn
    from experience_journal import ExperienceJournal
    from types import SimpleNamespace
    b=SimpleNamespace(_active_workspace_chat='fixture',_open_native_start_menu=Mock(),_push_event=Mock())
    specialist=Mock();answer=Mock()
    r=decider_public_turn(b,'abra o menu iniciar',budget(),None,answer=answer,specialist=specialist,
        request=lambda *_:decider_fixture(confidence=.40),journal_factory=lambda:ExperienceJournal(tmp_path))
    assert not r['dispatched'] and r['status']=='DECIDER_UNCONFIRMED'
    b._open_native_start_menu.assert_not_called()
    def changed(*args):
        b._active_workspace_chat='other'
        return decider_fixture()
    r=decider_public_turn(b,'abra o menu iniciar',budget(),None,answer=answer,specialist=specialist,
        request=changed,journal_factory=lambda:ExperienceJournal(tmp_path))
    assert r['status']=='DELIBERATION_SCOPE_CHANGED'
    b._open_native_start_menu.assert_not_called();specialist.assert_not_called()


def test_decider_verified_native_sequence_reused_with_all_steps_revalidated(tmp_path):
    from experience_journal import ExperienceJournal,record_decider,recall_decider
    from system_intent import system_sequence
    text='abra o menu iniciar e clique em configurações'
    plan=system_sequence(text)
    receipt={'source':'CLOUD','capability':'native_system_sequence','strategy':'sequence','code':'TRANSLATED','confidence':.95}
    result={'status':'EFFECT_VERIFIED','goal_verified':True,'dispatched':True,'operational_route':'NATIVE_SYSTEM_SEQUENCE',
        'sequence_results':[{'step':s,'status':'EFFECT_VERIFIED','goal_verified':True,'dispatched':True} for s in plan['steps']]}
    assert record_decider(ExperienceJournal(tmp_path),text,'1'*32,receipt,result)=='VERIFIED_EXPERIENCE_SAVED'
    decision,cached=recall_decider(ExperienceJournal(tmp_path),text)
    assert cached['source']=='LOCAL_MEMORY' and decision['effect']=='native_system_sequence'
    result['sequence_results'][1]['goal_verified']=False
    result['goal_verified']=False
    assert record_decider(ExperienceJournal(tmp_path),text,'2'*32,receipt,result)=='DECISION_LOGGED_NOT_LEARNED'
    assert recall_decider(ExperienceJournal(tmp_path),text) is None
