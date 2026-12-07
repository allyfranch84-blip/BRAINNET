"""K01: real plan consumer and authority; simulated native adapters, no UI."""
import threading
import time
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from browser_task_plan import begin_grounded_search, resume, invalidate_shell_plan, cancel_browser_task
from browser_goal_planner import BrowserGoalTracker
from situated_web_intent import internal_browser_sequence
from execution_authority import authorization_scope

def fixture(text='abra o navegador e pesquise Wikipédia, clique no primeiro link'):
    parsed=internal_browser_sequence(text)
    assert parsed and parsed['ordinal']
    ctx={'kind':'NATIVE_TAB','tab_id':'a','generation':2,'url':'https://example.org/','status':'LOADED'}
    tracker=BrowserGoalTracker()
    b=NS(_active_workspace_chat='chat',_browser_goal_sequence=None,_browser_goal_tracker=tracker)
    budget=NS(check_active=Mock(),cancellation_event=threading.Event(),deadline_monotonic=time.monotonic()+60)
    def nav(url,*,goal,semantic_context=None,complete_discovery=False):
        assert semantic_context==ctx
        assert not complete_discovery
        tracker.request(goal,'NAVIGATE_ACTIVE',tab_id='a',previous_generation=2)
        return {'status':'BROWSER_REQUESTED','reply':'Solicitado','dispatched':False}
    b._contextual_site_navigation=Mock(side_effect=nav)
    b._situated_web_request=Mock(return_value={'status':'OBSERVED','reply':'Destino observado no adaptador simulado'})
    with authorization_scope(threading.Event()):
        out=begin_grounded_search(b,parsed,ctx,budget)
    assert out['task_plan']['completed']==0
    assert out['task_plan']['total']==2
    assert out['goal_verified'] is False if 'goal_verified' in out else True
    return b,budget,tracker,ctx,out

def observed(b,tracker,ctx):
    url=b._contextual_site_navigation.call_args.args[0]
    new={**ctx,'url':url,'generation':3}
    tracker.observe('status','a',{'ok':True,'visible':True,'status':'LOADED','url':url,'generation':3})
    return new

@pytest.mark.parametrize('text',[
    'abra o navegador e pesquise Wikipédia, clique no primeiro link',
    'abra o navegador interno e pesquise astronomia e depois clique no segundo resultado',
    'abra o navegador interno e pesquise google no google pesquise gemini clique no primeiro link',
])
def test_search_then_ordinal(text):
    b,budget,tracker,ctx,out=fixture(text)
    original=b._browser_task_plan
    b._situated_web_request.assert_not_called()
    invalidate_shell_plan(b,'status','a')
    assert b._browser_task_plan is original
    with authorization_scope(threading.Event()):
        assert resume(b,ctx,budget)['status']=='PLAN_WAITING'
    assert b._browser_task_plan is original
    new=observed(b,tracker,ctx)
    with authorization_scope(threading.Event()):
        result=resume(b,new,budget)
        assert resume(b,new,budget)['status']=='TARGET_REQUIRED'
    assert result['status']=='PLAN_COMPLETED'
    assert result['task_plan']['completed']==2
    assert result['task_plan']['task_id']==out['task_plan']['task_id']
    assert result['task_plan']['receipts'][0]['status']=='SEARCH_LOADED'
    assert result['goal_verified'] is False
    assert b._situated_web_request.call_count==1
    typed=b._situated_web_request.call_args.kwargs['typed']
    assert typed['results_only'] is True
    assert typed['expected_context']==new
    assert typed['value']==internal_browser_sequence(text)['ordinal']['rank']

def test_no_command_no_click():
    b,budget,tracker,ctx,_=fixture()
    new=observed(b,tracker,ctx)
    with pytest.raises(PermissionError):resume(b,new,budget)
    b._situated_web_request.assert_not_called()
    assert b._browser_task_plan is None

@pytest.mark.parametrize('change',[{'tab_id':'b'},{'generation':4},{'url':'https://example.net/'}])
def test_document_change_revokes_plan(change):
    b,budget,tracker,ctx,_=fixture()
    new={**observed(b,tracker,ctx),**change}
    with authorization_scope(threading.Event()):
        assert resume(b,new,budget)['status']=='TARGET_CHANGED'
    b._situated_web_request.assert_not_called()
    assert b._browser_task_plan is None

@pytest.mark.parametrize('action,key',[('reload','a'),('navigate','a'),('close','a'),('show','b'),('stop','a')])
def test_manual_change_invalidates(action,key):
    b,budget,tracker,ctx,_=fixture()
    invalidate_shell_plan(b,action,key)
    assert b._browser_task_plan is None
    b._situated_web_request.assert_not_called()

def test_cancel_and_expiry():
    for mode in ('cancel','expire','chat'):
        b,budget,tracker,ctx,_=fixture()
        new=observed(b,tracker,ctx)
        if mode=='cancel':cancel_browser_task(b)
        elif mode=='expire':b._browser_task_plan['expires']=time.monotonic()-1
        else:b._active_workspace_chat='other'
        with authorization_scope(threading.Event()):
            assert resume(b,new,budget)['status']=='TARGET_REQUIRED'
        b._situated_web_request.assert_not_called()

@pytest.mark.parametrize('status',['BROWSER_REQUESTED','MOTOR_UNCONFIRMED','RESPONSE_CHOICE_REQUIRED'])
def test_unverified_or_choice_never_replays(status):
    b,budget,tracker,ctx,_=fixture()
    new=observed(b,tracker,ctx)
    b._situated_web_request.return_value={'status':status,'reply':'fixture'}
    with authorization_scope(threading.Event()):
        result=resume(b,new,budget)
        assert resume(b,new,budget)['status']=='TARGET_REQUIRED'
    assert result['status']==('RESPONSE_CHOICE_REQUIRED' if status=='RESPONSE_CHOICE_REQUIRED' else 'PARTIAL')
    assert result['task_plan']['completed']==1
    assert result['goal_verified'] is False
    assert b._situated_web_request.call_count==1
