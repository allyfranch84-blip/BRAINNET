"""Entity resolution contracts; responses are fixtures, not model accuracy."""
import hashlib
import json
import time
from collections import OrderedDict
from threading import Event
from types import SimpleNamespace
import pytest
import browser_task_plan as planner
import cognitive_context
import research_sources


class Budget:
    def __init__(self, seconds=45):
        self.deadline_monotonic=time.monotonic()+seconds
        self.cancellation_event=Event()
    def check_active(self):
        if self.cancellation_event.is_set():raise RuntimeError('cancelled')


class Bridge:
    def __init__(self,*responses):
        self.responses=list(responses)
        self.calls=[]
        self._active_workspace_chat='test-chat'
        self._browser_task_plan=None
    def _budgeted_conversation(self,prompt,**kwargs):
        self.calls.append((prompt,kwargs))
        result=self.responses.pop(0)
        if isinstance(result,tuple):raw,finish=result
        else:raw,finish=result,'stop'
        return SimpleNamespace(text=raw,finish_reason=finish,model='fixture',output_tokens=15)


@pytest.fixture(autouse=True)
def isolated_context(monkeypatch):
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{})
    monkeypatch.setattr(research_sources,'_evidence_cache',OrderedDict())


def access(target,kind='physical'):
    return json.dumps({'effect':'access','kind':kind,'target':target})


def test_reported_wrong_classification_reconsidered():
    b=Bridge(access('gemini'),'{"kind":"digital"}')
    r=planner.deliberate(b,'coloque o gemini',Budget())
    assert r['status']=='PLAN_PROPOSED' and r['dispatched'] is False
    resolution=r['intent_translation']['entity_resolution']
    assert resolution['initial_kind']=='physical' and resolution['review_kind']=='digital'
    assert resolution['status']=='MODEL_KIND_CONFLICT'
    assert not resolution['identity_verified'] and not resolution['action_authorized']
    assert len(b.calls)==2
    assert b._browser_task_plan['steps'][0]['value']=='gemini'


def test_diagnostic_never_creates_a_plan():
    b=Bridge(access('gemini'),'{"kind":"digital"}')
    r=planner.deliberate(b,'coloque o gemini',Budget(),diagnostic_only=True)
    assert r['semantic_proposal']['kind']=='digital'
    assert '\nEntidade: ' in r['reply']
    assert b._browser_task_plan is None and not r['dispatched']


def test_registered_destination_outweighs_kind_without_extra_model():
    b=Bridge(access('YouTube'))
    r=planner.deliberate(b,'bote o YouTube na tela',Budget())
    assert r['status']=='PLAN_PROPOSED' and len(b.calls)==1
    assert 'REGISTERED_OR_LITERAL_WEB_DESTINATION' in r['intent_translation']['entity_resolution']['evidence']


def test_loaded_host_is_a_candidate_not_identity(monkeypatch):
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{'internal_browser':{'host':'gemini.google.com','status':'LOADED'}})
    b=Bridge(access('gemini'))
    r=planner.deliberate(b,'coloque o gemini',Budget(),diagnostic_only=True)
    e=r['intent_translation']['entity_resolution']
    assert e['evidence']==['OBSERVED_HOST_LABEL'] and not e['identity_verified']
    assert len(b.calls)==1 and b._browser_task_plan is None


def test_unloaded_host_does_not_resolve_kind(monkeypatch):
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{'internal_browser':{'host':'gemini.google.com','status':'PENDING'}})
    b=Bridge(access('gemini'),'{"kind":"unknown"}')
    r=planner.deliberate(b,'coloque o gemini',Budget())
    assert r['code']=='ENTITY_KIND_UNCONFIRMED' and b._browser_task_plan is None
    assert r['intent_translation']['entity_resolution']['evidence']==[]


def test_physical_agreement_cannot_dispatch_old_route():
    b=Bridge(access('geladeira'),'{"kind":"physical"}')
    r=planner.deliberate(b,'abra a geladeira',Budget())
    assert r['code']=='PHYSICAL_ENTITY_UNCONFIRMED' and not r['dispatched']
    assert b._browser_task_plan is None


def test_figurative_intent_does_not_run_entity_review():
    b=Bridge('{"effect":"answer","kind":"abstract","target":""}')
    r=planner.deliberate(b,'abra a mente',Budget(),answer=lambda:{'status':'CONVERSATION','reply':'Metáfora','dispatched':False})
    assert r['status']=='CONVERSATION' and len(b.calls)==1 and b._browser_task_plan is None


def test_cached_evidence_is_bounded_and_read_only():
    key=hashlib.sha256(b'gemini').hexdigest()
    rows=[{'title':'Google Gemini','extract':'modelo de IA '+('x'*500)},{'title':'Gemini (constelação)','extract':'constelação'}]
    now=time.monotonic()
    research_sources._evidence_cache[key]=(now,rows)
    b=Bridge(access('gemini'),'{"kind":"digital"}')
    r=planner.deliberate(b,'coloque o gemini',Budget(),diagnostic_only=True)
    evidence=r['intent_translation']['entity_resolution']
    assert evidence['source_titles']==['Google Gemini','Gemini (constelação)']
    assert 'modelo de IA' in b.calls[1][0] and 'x'*400 not in b.calls[1][0]
    copy=research_sources.peek_wikipedia_extracts('Gemini',clock=lambda:now+1)
    copy[0]['title']='altered'
    assert rows[0]['title']=='Google Gemini'
    assert research_sources.peek_wikipedia_extracts('gemini',clock=lambda:now+1801)==[]
    assert research_sources._evidence_cache[key][0]==now


@pytest.mark.parametrize('review',[('not-json','stop'),('{"kind":"digital"}','length'),('{"kind":"other"}','stop')])
def test_bad_review_never_creates_plan(review):
    b=Bridge(access('gemini'),review)
    r=planner.deliberate(b,'coloque o gemini',Budget())
    assert r['code']=='ENTITY_KIND_UNCONFIRMED' and b._browser_task_plan is None


def test_low_remaining_budget_does_not_retry():
    b=Bridge(access('gemini'))
    r=planner.deliberate(b,'coloque o gemini',Budget(seconds=4))
    assert r['code']=='ENTITY_KIND_UNCONFIRMED' and len(b.calls)==1
    assert r['intent_translation']['entity_resolution']['status']=='ENTITY_REVIEW_BUDGET_UNAVAILABLE'
