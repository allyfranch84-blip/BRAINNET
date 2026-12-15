"""Focused integration regressions: disposable data and fake local HTTP, no live capture."""
import ast
import json
import threading
import time
from pathlib import Path
from adaptive_resource_controller import SharedTaskBudget, ExecutionLimits
from moac_discourse import archive_source_relations
from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE

def test_old_empty_source_is_backfilled_and_reused(tmp_path):
    source={"title":"Sinapse","url":"https://pt.wikipedia.org/?oldid=71101754",
            "extract":"Sinapses são zonas ativas de contato entre neurônios. Uma sinapse é composta por três grandes compartimentos: membrana da célula pré-sináptica, fenda sináptica e membrana pós-sináptica."}
    path=tmp_path/"memory.db"
    index=ConceptualIndex(path)
    assert index.ingest_public(PUBLIC_SCOPE,source,(),origin_scope="chat-a")["added"]==0
    def store(scope,row,candidates):
        return index.ingest_public(PUBLIC_SCOPE,row,candidates,origin_scope=scope)["added"]
    cached=index.public_sources("sinapse")[0]
    receipt=archive_source_relations(cached,"chat-a",store)
    assert receipt["added"]==4 and receipt["status"]=="SOURCE_EXTRACTED"
    assert archive_source_relations(cached,"chat-a",store)["added"]==0
    fresh=ConceptualIndex(path,read_only=True)
    relations=fresh.query(PUBLIC_SCOPE,"sinapse",role="subject")
    assert len(relations)==4
    assert all(not row["facts_verified"] and fresh.evidence(PUBLIC_SCOPE,row["unit_id"]) in source["extract"] for row in relations)

class Response:
    def __init__(self,value):self.value=value
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def read(self,limit=-1):return json.dumps(self.value).encode()

def make_budget(calls=3):
    return SharedTaskBudget("a","BALANCED",time.monotonic()+90,threading.Event(),ExecutionLimits(3,calls,1,4096))

def test_public_encoder_actual_rank_and_cpu_request(monkeypatch):
    from hdc_projector import rank_public_neighbors
    monkeypatch.delenv("BRAINNET_EMBEDDING_MODEL",raising=False)
    calls=[]
    def opener(req,timeout):
        calls.append(req)
        if isinstance(req,str):return Response({"models":[{"name":"all-minilm:latest"},{"name":"qwen3:4b-thinking"}]})
        data=json.loads(req.data)
        assert data["model"]=="all-minilm:latest"
        assert data["options"]["num_gpu"]==0 and data["keep_alive"]==0
        assert data["input"]==["raiz","a","b","c"]
        return Response({"model":"all-minilm:latest","embeddings":[[1,0],[0,1],[1,0],[-1,0]],"prompt_eval_count":4})
    budget=make_budget()
    receipt=rank_public_neighbors("raiz",["a","b","c"],budget,opener=opener)
    assert receipt["status"]=="RANKED" and receipt["ranked"]==["b","a","c"]
    assert receipt["input_tokens"]==4 and not receipt["facts_verified"]
    assert budget.snapshot()["inference_calls_used"]==1 and budget.snapshot()["inflight"]==0
    assert len(calls)==2

def test_encoder_does_not_steal_final_call_or_invent_candidates(monkeypatch):
    from hdc_projector import rank_public_neighbors
    def fail(*args,**kwargs):raise AssertionError("unexpected network")
    assert rank_public_neighbors("raiz",["a","b","c"],make_budget(1),opener=fail)["status"]=="DEFERRED"
    assert rank_public_neighbors("raiz",["a","b"],make_budget(),opener=fail)["ranked"]==["a","b"]

def test_consumer_wiring_is_present_not_runtime_proof():
    source=(Path(__file__).parent/"BRAINNET.py").read_text(encoding="utf8")
    ast.parse(source)
    assert "receipt=archive_source_relations(row,scope" in source
    assert "ranked=rank_public_neighbors(name,neighbors,budget)" in source
    assert "BRAINNET_WAVES_ROLE_SHADOW','1'" in source
    assert "self._kernel.get_foveal_attention()" in source



def test_moac_and_waves_share_minimal_resource_pressure(monkeypatch):
    import workspace_runtime
    from wave_auxiliary_budget import resource_receipt,WaveAuxiliaryBudget
    from moac_focus import CognitiveFocus
    from types import SimpleNamespace
    kernel=SimpleNamespace(_adaptive_observer=None)
    original=workspace_runtime.auxiliary_resource_receipt
    monkeypatch.setattr(workspace_runtime,'auxiliary_resource_receipt',
        lambda k:original(k,clock=lambda:10.,memory_reader=lambda:512*1024*1024))
    evidence=resource_receipt(kernel)
    assert evidence['state']=='CRITICAL'
    gate=WaveAuxiliaryBudget(task_reader=lambda:None,receipt_reader=lambda:resource_receipt(kernel))
    assert gate.session().run(lambda:'optional work') is None
    focus=CognitiveFocus(clock=lambda:10.)
    decisions=focus.observe_task({'status':'CONVERSATION','reply':'Texto de teste.'},
        {'task_id':'fixture','inflight':0,'inference_calls_used':1,'backend':'ollama'},
        resources=evidence,chat_scope='chat')
    assert decisions and 'CATALOGED' not in decisions
    # Same actual consumer boundary in the kernel; not a physical run.
    source=(Path(__file__).parent/'BRAINNET.py').read_text(encoding='utf8')
    assert "resources = resource_receipt(kernel)" in source



def test_existing_deliberation_context_projects_scoped_history_once(monkeypatch):
    import cognitive_context as context
    import moac_taught_relations
    import genesis_scene
    from types import SimpleNamespace
    monkeypatch.setattr(moac_taught_relations,'reviewed_planning_relations',lambda *a:())
    monkeypatch.setattr(genesis_scene,'planner_hint',lambda *a:{})
    monkeypatch.setattr(context,'shared_public_planning_memory',lambda *a:{})
    memory=object()
    b=SimpleNamespace(_active_workspace_chat='chat',_cognitive_context=memory)
    calls=[]
    def working(bridge,request):
        calls.append((bridge,request))
        return {'turns':[{'source_id':'a'}],'evidence':[{'quote':'restrição literal'}],
                'facts_verified':False,'action_authorized':False,
                'turboquant_context':{'status':'DIAGNOSTIC'}}
    monkeypatch.setattr(context,'conversational_working_context',working)
    shared=context.deliberation_context(b,'pedido',None,snapshot={})
    assert len(calls)==1 and shared['working_memory']['evidence'][0]['quote']=='restrição literal'
    assert 'turboquant_context' not in shared['working_memory']
    assert not shared['action_authorized']
    import pytest
    def changed(*a):
        b._active_workspace_chat='other'
        return working(*a)
    monkeypatch.setattr(context,'conversational_working_context',changed)
    with pytest.raises(ValueError,match='DELIBERATION_SCOPE_CHANGED'):
        context.deliberation_context(b,'pedido',None,snapshot={})



def test_shared_goal_continuity_uses_existing_workspace_and_browser_owners(monkeypatch):
    from types import SimpleNamespace
    from abstract_understanding import GoalFrame
    import cognitive_context as context
    import moac_taught_relations
    import genesis_scene
    monkeypatch.setattr(moac_taught_relations,'reviewed_planning_relations',lambda *a:())
    monkeypatch.setattr(genesis_scene,'planner_hint',lambda *a:{})
    monkeypatch.setattr(context,'shared_public_planning_memory',lambda *a:{})
    memory=context.CognitiveContext(None)
    memory.remember_goal(GoalFrame('browser','search',(('query','PRIVATE_QUERY'),),
        ('scope',),('results_observed',)),scope='chat',status='PENDING')
    b=SimpleNamespace(_active_workspace_chat='chat',_cognitive_context=memory,
        _browser_task_progress={'task_id':'private-task','chat':'chat','tab_id':'tab',
        'status':'PLAN_COMPLETED','detail':'PRIVATE_DETAIL'})
    browser={'kind':'NATIVE_TAB','tab_id':'tab','status':'LOADED','url':'https://example.org/'}
    shared=context.deliberation_context(b,'o que falta?',browser,snapshot={})
    continuity=shared['goal_continuity']
    assert continuity['workspace_goal']['missing']==['scope']
    assert continuity['workspace_goal']['status']=='PENDING'
    assert continuity['browser_progress']['status']=='PLAN_COMPLETED'
    assert not continuity['browser_progress']['goal_verified']
    assert not continuity['workspace_goal']['action_authorized']
    assert 'PRIVATE' not in repr(continuity) and 'private-task' not in repr(continuity)
    assert 'browser_progress' not in context.deliberation_context(b,'pedido',
        {**browser,'tab_id':'other'},snapshot={})['goal_continuity']
    b._active_workspace_chat='other'
    assert 'goal_continuity' not in context.deliberation_context(b,'pedido',browser,snapshot={})
    b._active_workspace_chat='chat'
    memory.clear_goal_focus('chat')
    assert 'workspace_goal' not in context.deliberation_context(b,'pedido',browser,snapshot={})['goal_continuity']


def test_existing_verified_note_reference_is_not_live_evidence():
    from abstract_understanding import GoalFrame
    from cognitive_context import CognitiveContext
    m=CognitiveContext(None)
    m.remember_goal(GoalFrame('note','read',(('title','private title'),),
        postconditions=('present_in_reply',),origin='VERIFIED_RESOURCE'),
        scope='chat',status='VERIFIED_REFERENCE',
        resource={'id':'private-id','title':'private title','revision':1})
    p=m.goal_projection('chat')
    assert p['status']=='VERIFIED_REFERENCE'
    assert p['requires_revalidation'] and not p['goal_verified']
    assert 'private' not in repr(p)
    assert m.goal_projection('other') is None



def test_shared_deliberation_uses_actual_registered_capabilities(monkeypatch):
    from types import SimpleNamespace
    import cognitive_context as context
    import moac_taught_relations
    import genesis_scene
    monkeypatch.setattr(moac_taught_relations,'reviewed_planning_relations',lambda *a:())
    monkeypatch.setattr(genesis_scene,'planner_hint',lambda *a:{})
    monkeypatch.setattr(context,'shared_public_planning_memory',lambda *a:{})
    b=SimpleNamespace(_active_workspace_chat='chat',_window=object(),
        _kernel=SimpleNamespace(minimal_mode=True,eye=object()),
        _translate_desktop_goal=lambda *a:None)
    shared=context.deliberation_context(b,'pedido',None,snapshot={})
    state=shared['operational_self']
    assert state['capabilities']['desktop_control_focus']['status']=='AVAILABLE_TO_REQUEST'
    assert state['capabilities']['browser_navigation']['status']=='NOT_REGISTERED'
    assert not state['action_authorized'] and not state['effect_verified']


def test_existing_failure_journal_projects_only_relevant_recurrence():
    from cognitive_reflection import ReflectionJournal,historical_failure_hint
    journal=ReflectionJournal()
    for code in ('APP_NOT_ENUMERATED','OPEN_APP_NOT_GROUNDED','APP_NOT_ENUMERATED'):
        journal.record({'status':'ACTION_BLOCKED','code':code,'reply':'PRIVATE'},'PRIVATE_TASK')
    hint=historical_failure_hint(journal,'APP_NOT_ENUMERATED')
    assert hint['prior_count']==2 and hint['requires_revalidation']
    assert not hint['goal_verified'] and not hint['execution_authorized']
    assert 'PRIVATE' not in repr(hint) and 'task_id' not in hint
    assert historical_failure_hint(journal,'UNKNOWN') is None
    assert historical_failure_hint(None,'APP_NOT_ENUMERATED') is None



def test_uncertain_motor_effect_reaches_existing_reflection_and_moac(tmp_path):
    from cognitive_reflection import ReflectionJournal,historical_failure_hint
    from moac_focus import CognitiveFocus
    path=tmp_path/'failures.sqlite3'
    journal=ReflectionJournal(path)
    focus=CognitiveFocus(clock=lambda:10.)
    investigation={'status':'FRESH_METADATA','channels':{'spatial':{'version':1}},
        'effect_verified':False,'goal_verified':False,'action_authorized':False,
        'requires_replan':True,'replay_allowed':False}
    outcome={'status':'INPUT_SENT','dispatched':True,'reply':'PRIVATE_REPLY',
             'effect_investigation':investigation,'visual':{'type':'scene'}}
    row=journal.record(outcome,'task1')
    assert row['status']=='GOAL_UNVERIFIED'
    assert row['code']=='MOTOR_EFFECT_METADATA_ONLY'
    assert not row['goal_verified'] and not row['execution_authorized']
    assert focus.observe_task(outcome,{'task_id':'task1','inflight':0,'inference_calls_used':0},
        resources={'state':'CRITICAL','timestamp':10.})==['CATALOGED']
    assert focus.snapshot()['by_kind']=={'FAILURE':1}
    assert focus.snapshot()['facts_promoted']==0
    hint=historical_failure_hint(ReflectionJournal(path),row['code'])
    assert hint['prior_count']==1 and hint['requires_revalidation']
    assert b'PRIVATE_REPLY' not in path.read_bytes()
    assert outcome['status']=='INPUT_SENT' and outcome['effect_investigation']==investigation
    for result in ({**outcome,'status':'EFFECT_VERIFIED'},
                   {**outcome,'dispatched':False},
                   {**outcome,'effect_investigation':{**investigation,'replay_allowed':True}},
                   {'status':'PARTIAL','dispatched':True}):
        assert journal.record(result,'other') is None


def test_missing_reobservation_does_not_create_verified_competence():
    from cognitive_reflection import ReflectionJournal
    from moac_focus import CognitiveFocus
    investigation={'status':'NO_FRESH_METADATA','channels':{},
        'effect_verified':False,'goal_verified':False,'action_authorized':False,
        'requires_replan':True,'replay_allowed':False}
    result={'status':'PARTIAL','dispatched':None,'effect_investigation':investigation}
    r=ReflectionJournal().record(result,'task')
    assert r['status']=='GOAL_UNVERIFIED' and r['code']=='MOTOR_EFFECT_OBSERVATION_MISSING'
    assert not r['goal_verified']
    f=CognitiveFocus()
    assert f.observe_task(result,{'task_id':'task','inflight':0,'inference_calls_used':0})==['CATALOGED']
    assert f.snapshot()['by_kind']=={'FAILURE':1}



def test_deliberation_reuses_existing_proprioception_without_new_sensor(monkeypatch):
    from types import SimpleNamespace
    from global_proprioception import GlobalProprioception
    import cognitive_context as context
    import moac_taught_relations
    import genesis_scene
    monkeypatch.setattr(moac_taught_relations,'reviewed_planning_relations',lambda *a:())
    monkeypatch.setattr(genesis_scene,'planner_hint',lambda *a:{})
    monkeypatch.setattr(context,'shared_public_planning_memory',lambda *a:{})
    def forbidden():raise AssertionError('no native sampling')
    body=GlobalProprioception(topology_reader=forbidden,human_reader=forbidden)
    body.record_agent(None,adapter='CHROMIUM_CDP',local=(40,60))
    b=SimpleNamespace(_kernel=SimpleNamespace(global_proprioception=body),
        _active_workspace_chat='chat')
    r=context.deliberation_context(b,'pedido',None,snapshot={})
    hint=r['operational_self']['proprioception']
    assert hint['agent_adapter']=='CHROMIUM_CDP'
    assert hint['agent_coordinate_space']=='BROWSER_CSS_VIEWPORT'
    assert not hint['agent_monitor_assignment_available']
    assert not hint['marker_visibility_verified'] and not hint['action_authorized']
    assert not hasattr(b,'_global_proprioception')
