"""K03: synthetic LLM outputs, real plan consumer, native boundary fake."""
import json
import time
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
import browser_task_plan as planner
import cognitive_context
from execution_authority import command_authority, authorization_scope
from browser_goal_planner import BrowserGoalTracker
from test_kernel_k02_continuation import Host, CTX, URL, wait_worker

REQUESTS=[
    'Localize fixture na web e vá até o primeiro item apresentado',
    'Quero a busca de fixture e a abertura do primeiro resultado',
    'Encontre fixture na internet e entre na primeira opção da lista',
]
def setup(monkeypatch,request=REQUESTS[0],decision=None):
    host=Host();tracker=BrowserGoalTracker()
    initial={**CTX,'generation':1,'url':'https://example.net/'}
    bridge=NS(_active_workspace_chat='chat',_embedded_browser=host,_browser_goal_tracker=tracker,
              _browser_goal_sequence=None,_browser_task_plan=None)
    budget=NS(check_active=Mock())
    proposed=decision or {'route':'web','recipient':'','steps':[{'op':'search','value':'fixture'},{'op':'follow_result','value':1}]}
    outputs=[{'effect':'web_plan','kind':'none','target':''},proposed]
    bridge._budgeted_conversation=Mock(side_effect=[NS(text=json.dumps(o),finish_reason='stop') for o in outputs])
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{})
    def navigate(url,*,goal,semantic_context,complete_discovery,reserved_tab_id):
        assert url==URL and semantic_context==initial and reserved_tab_id.startswith('web-')
        tracker.request(goal,'NAVIGATE_ACTIVE',tab_id='tab',previous_generation=1)
        return {'status':'BROWSER_REQUESTED','reply':'Pesquisa solicitada.'}
    bridge._contextual_site_navigation=Mock(side_effect=navigate)
    result=planner.deliberate(bridge,request,budget,initial)
    return bridge,tracker,host,initial,budget,result

@command_authority
def confirm(bridge,context,budget):
    return planner.resume(bridge,context,budget,confirmed=True)

@pytest.mark.parametrize('request_text',REQUESTS)
def test_semantic_plan_confirmation_then_real_continuation(monkeypatch,request_text):
    b,t,h,ctx,budget,r=setup(monkeypatch,request_text)
    assert r['status']=='PLAN_PROPOSED' and r['dispatched'] is False
    assert b._budgeted_conversation.call_count==2
    p=b._browser_task_plan
    assert r['task_plan']['task_id']==p['task_id']
    assert r['task_plan']['dependencies']==[[0,1]]
    assert p['frames'][0].origin=='SEMANTIC_PROPOSAL'
    b._contextual_site_navigation.assert_not_called()
    assert planner.resume(b,ctx,budget)['status']=='PLAN_PROPOSED'
    b._contextual_site_navigation.assert_not_called()
    start=confirm(b,ctx,budget)
    assert start['task_plan']['task_id']==p['task_id']
    assert start['task_plan']['continuation']=='AUTOMATIC_SCOPED'
    assert h.effects==[]
    t.observe('status','tab',{'ok':True,'visible':True,'status':'LOADED','url':URL,'generation':2})
    wait_worker(b)
    assert h.effects==['pointer_path','pointer_event']
    assert b._browser_task_progress['status']=='PLAN_COMPLETED'
    assert b._browser_task_progress['receipts'][-1]['destination_verified'] is True
    assert b._browser_task_plan is None

@pytest.mark.parametrize('change',['context','chat','expired','step'])
def test_confirmation_is_bound_to_original_proposal(monkeypatch,change):
    b,t,h,ctx,budget,r=setup(monkeypatch)
    if change=='context':ctx={**ctx,'generation':9}
    elif change=='chat':b._active_workspace_chat='other'
    elif change=='expired':b._browser_task_plan['expires']=time.monotonic()-1
    else:b._browser_task_plan['steps'][1]['value']=2
    if change=='step':
        with pytest.raises(PermissionError):confirm(b,ctx,budget)
    else:assert confirm(b,ctx,budget)['status']=='TARGET_CHANGED'
    b._contextual_site_navigation.assert_not_called()
    assert h.effects==[]

@pytest.mark.parametrize('text,steps',[
    ('Não localize fixture e abra o primeiro resultado',[{'op':'search','value':'fixture'},{'op':'follow_result','value':1}]),
    ('Qual o primeiro resultado de fixture?',[{'op':'search','value':'fixture'},{'op':'follow_result','value':1}]),
    ('Localize fixture e abra o primeiro resultado',[{'op':'search','value':'fixture'},{'op':'follow_result','value':2}]),
    ('Localize fixture e abra o primeiro resultado',[{'op':'search','value':'fix'},{'op':'follow_result','value':1}]),
    ('Localize fixture e abra o primeiro resultado',[{'op':'search','value':'inventado'},{'op':'follow_result','value':1}]),
    ('Encontre fixture no DuckDuckGo e abra o primeiro resultado',[{'op':'search','value':'fixture'},{'op':'follow_result','value':1}]),
    ('Encontre fixture e abra o primeiro resultado orgânico',[{'op':'search','value':'fixture'},{'op':'follow_result','value':1}]),
    ('Encontre fixture e abra o primeiro resultado, escreva oi',[{'op':'search','value':'fixture'},{'op':'follow_result','value':1},{'op':'write','value':'oi'}]),
])
def test_invalid_or_unsupported_plan_does_not_dispatch(monkeypatch,text,steps):
    b,t,h,ctx,budget,r=setup(monkeypatch,text,{'route':'web','recipient':'','steps':steps})
    assert r['status']=='CLARIFICATION_REQUIRED'
    assert b._browser_task_plan is None
    b._contextual_site_navigation.assert_not_called()

def test_duplicate_model_fields_rejected():
    raw='{"route":"web","recipient":"","steps":[{"op":"search","value":"fixture","value":"fixture"},{"op":"follow_result","value":1}]}'
    assert planner.parse_decision(raw,REQUESTS[0]) is None

def test_no_live_authority_no_search(monkeypatch):
    b,t,h,ctx,budget,r=setup(monkeypatch)
    with pytest.raises(PermissionError):planner.resume(b,ctx,budget,confirmed=True)
    b._contextual_site_navigation.assert_not_called()
    assert b._browser_task_plan is None

def test_no_grant_no_implicit_click(monkeypatch):
    b,t,h,ctx,budget,r=setup(monkeypatch)
    import threading
    with authorization_scope(threading.Event()):
        result=planner.resume(b,ctx,budget,confirmed=True)
    assert result['task_plan']['continuation']=='UNAVAILABLE'
    assert b._browser_task_plan is None
    assert h.effects==[]


@pytest.mark.parametrize('request_text',REQUESTS)
def test_unseen_phrasings_reach_semantic_route(request_text):
    assert planner.candidate_request(request_text)
    assert not planner.grounded_fast_path(request_text)

def test_literal_compound_keeps_k02_fast_path():
    assert planner.grounded_fast_path('abra o navegador e pesquise Wikipédia, clique no primeiro link')

def test_confirm_is_distinct_from_resume():
    assert planner.confirmation_request('Execute o plano!')
    assert planner.resume_request('continue o plano')
    assert not planner.confirmation_request('continue o plano')
    assert not planner.confirmation_request('execute o plano?')

def test_long_literal_query_keeps_existing_limit():
    query=' '.join(['história da astronomia']*9)
    assert 160<len(query)<=300
    request='Localize '+query+' e abra o primeiro resultado'
    decision={'route':'web','recipient':'','steps':[{'op':'search','value':query},{'op':'follow_result','value':1}]}
    assert planner.parse_decision(json.dumps(decision,ensure_ascii=False),request)==decision

def test_public_receipt_does_not_retain_literal_query_or_url(monkeypatch):
    b,t,h,ctx,budget,r=setup(monkeypatch)
    confirm(b,ctx,budget)
    t.observe('status','tab',{'ok':True,'visible':True,'status':'LOADED','url':URL,'generation':2})
    wait_worker(b)
    serialized=json.dumps(b._browser_task_progress['receipts'])
    assert 'https://' not in serialized and 'fixture' not in serialized
