"""R04.1: supervised name resolution, not native browser execution."""
import time
from types import SimpleNamespace
from threading import Event

import pytest
import browser_task_plan as planner
import browser_goal_sequence as sequence
import browser_local_motor as motor
import cognitive_context
import execution_authority
from browser_goal_planner import WebGoal, BrowserGoalTracker
from internal_browser import search_url


class Budget:
    def __init__(self):
        self.deadline_monotonic=time.monotonic()+45
        self.cancellation_event=Event()

    def check_active(self):
        if self.cancellation_event.is_set():
            raise RuntimeError('cancelled')


class Bridge:
    def __init__(self):
        self._active_workspace_chat='chat-a'
        self._browser_task_plan=None
        self._browser_goal_tracker=BrowserGoalTracker()
        self._embedded_browser=object()
        self.calls=[]

    def _budgeted_conversation(self,*args,**kwargs):
        return SimpleNamespace(text='not json',finish_reason='stop')

    def _contextual_site_navigation(self,url,*,goal,**kwargs):
        self.calls.append((url,goal,kwargs))
        self._browser_goal_tracker.request(goal,'CREATE_TAB_AND_NAVIGATE')
        return {'status':'TAB_REQUESTED','reply':'requested','dispatched':False}


def loaded(url, generation=1):
    return {'ok':True,'visible':True,'status':'LOADED','url':url,'generation':generation}


def context(url,generation=1):
    return {'kind':'NATIVE_TAB','status':'LOADED','tab_id':'tab-a','generation':generation,'url':url}


@pytest.mark.parametrize('utterance,target', [
    ('abra o gemini','gemini'), ('acesse observatório solar','observatório solar'),
])
def test_unresolved_literal_target_is_generic(utterance,target):
    assert planner.named_opening_candidate(utterance)==target


@pytest.mark.parametrize('utterance', [
    'não abra o gemini','abra o gemini?','abra o paint','abra meu arquivo',
    'abra gemini e envie uma mensagem','abra https://gemini.google.com',
    'abra o google','explique como abrir gemini',
])
def test_no_ambiguous_private_compound_or_grounded_fallback(utterance):
    assert planner.named_opening_candidate(utterance) is None


def test_invalid_model_output_preserves_plan_without_action(monkeypatch):
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{})
    bridge=Bridge()
    r=planner.propose(bridge,'abra o gemini',Budget(),None)
    assert r['status']=='PLAN_PROPOSED' and r['dispatched'] is False
    assert r['task_plan']['reason']=='INVALID_INTENT_SCHEMA'
    assert bridge.calls==[]
    assert bridge._browser_task_plan['steps']==[{'op':'open_service','value':'gemini'}]


def test_search_and_candidate_are_distinct_and_revalidated(monkeypatch):
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda *a:None)
    bridge=Bridge()
    budget=Budget()
    planner.propose_named_discovery(bridge,'abra o gemini',budget,None,reason='TEST')
    p=bridge._browser_task_plan
    r=planner.resume(bridge,None,budget)
    assert r['task_plan']['phase']=='DISCOVERY_SEARCH' and r['goal_verified'] is False
    assert len(bridge.calls)==1 and bridge.calls[0][1].kind=='discover'
    assert bridge.calls[0][2]['complete_discovery'] is False
    assert planner.resume(bridge,None,budget)['status']=='PLAN_WAITING'
    assert len(bridge.calls)==1
    search=p['search_url']
    actual=search+'&hl=pt-BR'
    receipt=bridge._browser_goal_tracker.observe('show','tab-a',loaded(actual),requested_url=search)
    assert receipt['status']=='SEARCH_LOADED' and receipt['goal_verified'] is False
    monkeypatch.setattr(planner,'review_discovery_destination',lambda *a:({'url':'https://service.example.org/'},'CANDIDATE_REVALIDATED'))
    result=planner.resume(bridge,context(actual),budget)
    assert len(bridge.calls)==2 and bridge.calls[1][1].kind=='candidate'
    assert result['goal_verified'] is False
    assert result['task_plan']['completed']==0 and bridge._browser_task_plan is None


def test_changed_document_stops_before_review(monkeypatch):
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda *a:None)
    bridge=Bridge()
    budget=Budget()
    planner.propose_named_discovery(bridge,'abra o gemini',budget,None,reason='TEST')
    planner.resume(bridge,None,budget)
    search=bridge.calls[0][0]
    bridge._browser_goal_tracker.observe('show','tab-a',loaded(search),requested_url=search)
    def forbidden(*args):
        pytest.fail('review of replaced document')
    monkeypatch.setattr(planner,'review_discovery_destination',forbidden)
    r=planner.resume(bridge,context(search,generation=2),budget)
    assert r['status']=='TARGET_CHANGED' and len(bridge.calls)==1
    assert bridge._browser_task_plan is None


def test_revoked_authority_cannot_search(monkeypatch):
    bridge=Bridge()
    budget=Budget()
    planner.propose_named_discovery(bridge,'abra o gemini',budget,None,reason='TEST')
    def deny(*args):
        raise PermissionError('revoked')
    monkeypatch.setattr(execution_authority,'require_action_allowed',deny)
    with pytest.raises(PermissionError):
        planner.resume(bridge,None,budget)
    assert bridge.calls==[] and bridge._browser_task_plan is None


def test_review_rejects_changed_search_results(monkeypatch):
    bridge=Bridge()
    budget=Budget()
    search=search_url('google','gemini')
    row={'url':'https://gemini.google.com/','label':'Gemini','context':'Acessar o serviço','box':[0,0,100,100]}
    probes=iter([{'ok':True,'status':'OBSERVED','links':[row],'scroll':[0,0]},
                 {'ok':True,'status':'OBSERVED','links':[row],'scroll':[0,100]}])
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda *a:None)
    monkeypatch.setattr(motor,'run_local_operation',lambda *a,**k:next(probes))
    monkeypatch.setattr(sequence,'evaluate_candidates',lambda *a:1)
    selected,reason=planner.review_discovery_destination(bridge,context(search),budget,
        {'search_url':search,'steps':[{'op':'open_service','value':'gemini'}]})
    assert selected is None and reason=='SEARCH_DOCUMENT_CHANGED'


def test_review_rejects_ad_marked_candidate(monkeypatch):
    bridge=Bridge()
    budget=Budget()
    search=search_url('google','gemini')
    row={'url':'https://gemini.google.com/','label':'Gemini','sponsored':True,'box':[0,0,100,100]}
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda *a:None)
    monkeypatch.setattr(motor,'run_local_operation',lambda *a,**k:{'ok':True,'status':'OBSERVED','links':[row]})
    monkeypatch.setattr(sequence,'evaluate_candidates',lambda *a:pytest.fail('advertisement selected'))
    selected,reason=planner.review_discovery_destination(bridge,context(search),budget,
        {'search_url':search,'steps':[{'op':'open_service','value':'gemini'}]})
    assert selected is None


def test_tracker_does_not_treat_other_query_or_candidate_as_verified():
    tracker=BrowserGoalTracker()
    search=search_url('google','gemini')
    tracker.request(WebGoal(search,'discover','gemini'),'CREATE_TAB_AND_NAVIGATE')
    receipt=tracker.observe('show','tab-a',loaded(search_url('google','different')),requested_url=search)
    assert receipt['status']=='DESTINATION_UNCONFIRMED' and not receipt['goal_verified']
    url='https://gemini.google.com/'
    tracker.request(WebGoal(url,'candidate','gemini'),'CREATE_TAB_AND_NAVIGATE')
    receipt=tracker.observe('show','tab-a',loaded(url),requested_url=url)
    assert receipt['status']=='CANDIDATE_LOADED' and not receipt['goal_verified']
