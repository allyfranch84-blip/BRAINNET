"""Semantic transport regression; model outputs are fixtures, not accuracy tests."""
import json
from types import SimpleNamespace
from threading import Event
import pytest
import browser_task_plan as planner
import cognitive_context


class Budget:
    def __init__(self):
        self.cancellation_event=Event()
    def check_active(self):
        if self.cancellation_event.is_set():raise RuntimeError('cancelled')


class Bridge:
    def __init__(self,decision):
        self.decision=decision
        self._active_workspace_chat='chat-test'
        self._browser_task_plan=None
        self.calls=[]
    def _budgeted_conversation(self,prompt,**kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=json.dumps(self.decision,ensure_ascii=False),finish_reason='stop')


@pytest.fixture(autouse=True)
def context_fixture(monkeypatch):
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{})
    monkeypatch.setattr(planner,'resume',lambda *a:pytest.fail('unexpected dispatch'))


@pytest.mark.parametrize('utterance,target',[
    ('abre o gemini','gemini'),
    ('ponha em vista o gemini','gemini'),
    ('quero ver o gemini','gemini'),
    ('fale com o gemini','gemini'),
    ('bote o observatório solar na tela','observatório solar'),
    ('traga a interface do serviço Aurora para mim','Aurora'),
])
def test_same_semantic_goal_is_not_dependent_on_literal_opening_grammar(utterance,target):
    b=Bridge({'route':'entity','recipient':target,'steps':[]})
    r=planner.propose(b,utterance,Budget())
    assert r['status']=='PLAN_PROPOSED'
    assert r['dispatched'] is False
    assert r['task_plan']['reason']=='SEMANTIC_ENTITY_PROPOSAL'
    assert b._browser_task_plan['frames'][0].arguments()['value']==target
    assert b.calls[0]['intent_schema']==planner.intent_schema()
    assert len(b.calls)==1


@pytest.mark.parametrize('utterance,target',[
    ('não abra o gemini','gemini'),
    ('o que é gemini?','gemini'),
    ('quero saber o que é gemini','gemini'),
    ('mostre o supergemini','gemini'),
    ('abra o observatório','gemini'),
    ('mostre meu arquivo','meu arquivo'),
])
def test_invalid_entity_does_not_create_plan(utterance,target):
    assert planner.semantic_entity_target(utterance,target) is None


def test_existing_local_identity_is_not_web_discovery():
    b=Bridge({'route':'entity','recipient':'paint','steps':[]})
    assert planner.propose(b,'ponha o paint em vista',Budget()) is None
    assert b._browser_task_plan is None


def test_recovery_of_single_service_is_only_proposal():
    b=Bridge({'route':'web','recipient':'gemini','steps':[{'op':'open_service','value':'gemini'}]})
    r=planner.propose(b,'abre o gemini',Budget(),recovery=True)
    assert r['status']=='PLAN_PROPOSED' and r['dispatched'] is False
    assert r['task_plan']['reason']=='SEMANTIC_RECOVERY'


def test_recovery_does_not_start_new_search():
    b=Bridge({'route':'web','recipient':'','steps':[{'op':'search','value':'gemini'}]})
    assert planner.propose(b,'pesquise gemini',Budget(),recovery=True) is None
    assert b._browser_task_plan is None


def test_other_routes_remain_delegated():
    b=Bridge({'route':'other','recipient':'','steps':[]})
    assert planner.propose(b,'ligue a televisão',Budget()) is None
    assert b._browser_task_plan is None


def test_cancelled_task_never_creates_proposal():
    budget=Budget()
    budget.cancellation_event.set()
    b=Bridge({'route':'entity','recipient':'gemini','steps':[]})
    with pytest.raises(RuntimeError):planner.propose(b,'abre o gemini',budget)
    assert b._browser_task_plan is None
