"""Integration preflight: real scene graph + ontology + H-MEM SQLite recall.

Synthetic UIA rows and host binding callbacks only; no Windows acquisition,
personal database, model, operational consumer or motor invocation.
"""
import sqlite3
from copy import deepcopy
from unittest.mock import Mock

import pytest

from hmem_engine import HMemEngine
from hyperdimensional import FHRRHyperdimensionalEngine
from perceptual_concept_bridge import recall_revalidated_kind
from ui_scene_graph import build_scene_graph


@pytest.fixture
def memory(tmp_path):
    m = HMemEngine(FHRRHyperdimensionalEngine(dimension=64),
                   db_path=str(tmp_path / "hmem.db"))
    try:
        for scope, ref, obj in (("task-a", "doc:a", "ativar um comando"),
                                ("task-b", "doc:b", "segredo de outro escopo")):
            source = "Button tem como função " + obj + "."
            m.conceptual_index.ingest(scope, kind="document", reference=ref,
                label="Fixture", text=source, proposals=[{
                    "kind":"relation", "roles":{"subject":"Button",
                    "predicate":"has_function","object":obj},
                    "gloss":source,"start":0,"end":len(source)}])
        yield m
    finally:
        m._conn.close()


def scene(role="ButtonControl"):
    app = dict(hwnd=7, pid=8, process_started=1.0, window_rect=(0,0,100,100))
    graph = build_scene_graph(app=app,
        frame={"coordinate_space":"screen_physical","window_rect":app["window_rect"]},
        uia=[dict(name="PRIVATE_UI_LABEL",rect=(10,10,40,40),control_type=role,
                  is_enabled=True,is_offscreen=False,invoke_supported=True,runtime_id=(1,2))],
        observed_at=10.)
    observation={"status":"OBSERVED","scene":graph.to_dict()}
    return observation,dict(scope="task-a",observation_id=graph.observation_id,app=app),graph.elements[0].element_id


def invoke(m, *, role="ButtonControl", context=None, active=None, recall=None, clock=None, authorized=True):
    obs,binding,element=scene(role)
    return recall_revalidated_kind(obs,element_id=element,
        observation_id=binding["observation_id"],scope="task-a",
        recall=m.recall_concept if recall is None else recall,
        read_context=(lambda:deepcopy(binding)) if context is None else lambda:context(binding),
        check_active=(lambda:None) if active is None else active,
        context_authorized=authorized,clock=(lambda:11.) if clock is None else clock)


def dump(memory):
    with sqlite3.connect(memory.db_path) as conn:
        return list(conn.iterdump())


def test_existing_scene_and_real_hmem_scoped_read(memory):
    before=dump(memory)
    result=invoke(memory)
    assert result["status"]=="CANDIDATES" and result["context_rechecked"]
    assert result["provenance"]["kind"]=="Button"
    assert result["provenance"]["sources"]==["UIA"]
    assert len(result["memory"]["candidates"])==1
    row=result["memory"]["candidates"][0]
    assert row["reference"]=="doc:a"
    assert row["evidence"]=="Button tem como função ativar um comando."
    assert row["roles"]["subject"]=="Button"
    assert not row["execution_authorized"]
    assert not result["action_authorized"] and not result["facts_verified"]
    assert result["requires_revalidation"]
    assert "PRIVATE_UI_LABEL" not in repr(result)
    assert "segredo de outro escopo" not in repr(result)
    assert dump(memory)==before


@pytest.mark.parametrize("role,status",[("EditControl","NO_MATCH"),
    ("unknown-role","KIND_UNAVAILABLE")])
def test_no_match_and_unknown_are_not_answered(memory,role,status):
    r=invoke(memory,role=role)
    assert r["status"]==status
    assert not r["action_authorized"]
    assert not (r.get("memory") or {}).get("candidates")


@pytest.mark.parametrize("field,value",[("scope","task-b"),("observation_id","other"),
    ("hwnd",99),("pid",99),("process_started",2.),("window_rect",(0,0,90,90))])
def test_invalidate_after_real_recall(memory,field,value):
    calls=[]
    def context(b):
        calls.append(1)
        c=deepcopy(b)
        if len(calls)>1:
            if field in ("scope","observation_id"):
                c[field]=value
            else:
                c["app"][field]=value
        return c
    read=Mock(wraps=memory.recall_concept)
    r=invoke(memory,context=context,recall=read)
    read.assert_called_once_with("task-a","Button",role="subject",limit=8)
    assert r["status"]=="CONTEXT_CHANGED"
    assert r["memory"] is None and r["provenance"] is None
    assert not r["action_authorized"]


def test_no_authority_no_context_or_memory_calls(memory):
    context=Mock(side_effect=AssertionError("no read"))
    recall=Mock(side_effect=AssertionError("no recall"))
    r=invoke(memory,authorized=False,context=context,recall=recall)
    assert r["status"]=="AUTHORIZATION_REQUIRED"
    context.assert_not_called()
    recall.assert_not_called()


def test_cancel_during_read_discards_real_receipt(memory):
    cancelled=[]
    def recall(*args,**kwargs):
        result=memory.recall_concept(*args,**kwargs)
        cancelled.append(True)
        return result
    def active():
        if cancelled:
            raise RuntimeError("cancelled")
    r=invoke(memory,recall=recall,active=active)
    assert r["status"]=="TASK_INACTIVE" and r["memory"] is None


def test_expiration_during_read_discards_real_receipt(memory):
    times=iter((11.,16.))
    r=invoke(memory,clock=lambda:next(times))
    assert r["status"]=="CONTEXT_CHANGED" and r["memory"] is None


@pytest.fixture
def public_memory(memory):
    from moac_conceptual_memory import PUBLIC_SCOPE, ConceptualIndex
    from moac_semantic import source_candidates
    source={"title":"Button","url":"https://pt.wikipedia.org/?oldid=12345",
            "extract":"Button é um controle de interface."}
    candidates,_=source_candidates([source],PUBLIC_SCOPE)
    assert candidates, "fixture must use the existing public extraction grammar"
    assert memory.conceptual_index.ingest_public(PUBLIC_SCOPE,source,candidates,
        origin_scope="task-a")["added"]==1
    return memory,ConceptualIndex(memory.db_path,read_only=True)


def public_receipt(m):
    from moac_conceptual_memory import PUBLIC_SCOPE
    obs,binding,element=scene()
    binding["scope"]=PUBLIC_SCOPE
    return recall_revalidated_kind(obs,element_id=element,
        observation_id=binding["observation_id"],scope=PUBLIC_SCOPE,
        recall=m.recall_concept,read_context=lambda:deepcopy(binding),
        check_active=lambda:None,context_authorized=True,clock=lambda:11.)


def test_scene_hmem_public_moac_full_read_path(public_memory):
    from moac_vehicle import compose_perceived_public
    m,index=public_memory
    before=dump(m)
    r=compose_perceived_public(public_receipt(m),
        recall_public_evidence=index.recall_public_evidence,check_context=lambda:None)
    assert r["status"]=="PROPOSAL_REALIZED" and r["structural_verified"]
    assert "controle de interface" in r["text"]
    assert r["sources"]==["https://pt.wikipedia.org/?oldid=12345"]
    assert r["references"][0]["span"]=="Button é um controle de interface."
    assert not r["facts_verified"] and not r["identity_verified"] and not r["action_authorized"]
    assert "PRIVATE_UI_LABEL" not in repr(r) and "segredo de outro escopo" not in repr(r)
    assert dump(m)==before


def test_private_recall_never_becomes_public_composition(memory):
    from moac_vehicle import compose_perceived_public
    callback=Mock(side_effect=AssertionError("must not read public memory"))
    r=compose_perceived_public(invoke(memory),recall_public_evidence=callback,
                              check_context=lambda:None)
    assert r["status"]=="PUBLIC_SCOPE_REQUIRED" and r["text"] is None
    callback.assert_not_called()


@pytest.mark.parametrize("change,status",[
    ("truncated","EVIDENCE_INCOMPLETE"),("role","EVIDENCE_INCOMPLETE"),
    ("evidence","EVIDENCE_CHANGED"),("source_id","EVIDENCE_CHANGED")])
def test_incomplete_or_changed_public_evidence_is_not_realized(public_memory,change,status):
    from moac_vehicle import compose_perceived_public
    m,index=public_memory
    receipt=public_receipt(m)
    if change=="truncated":
        receipt["memory"]["truncated"]=True
    elif change=="role":
        receipt["memory"]["role"]="object"
    else:
        receipt["memory"]["candidates"][0][change]="altered"
    r=compose_perceived_public(receipt,recall_public_evidence=index.recall_public_evidence,
                              check_context=lambda:None)
    assert r["status"]==status and r["text"] is None
    assert not r["action_authorized"]


def test_context_change_during_public_recall_discards_text(public_memory):
    from moac_vehicle import compose_perceived_public
    m,index=public_memory
    changed=[]
    def recall(*a,**kw):
        out=index.recall_public_evidence(*a,**kw)
        changed.append(True)
        return out
    def check():
        if changed:
            raise RuntimeError("context changed")
    r=compose_perceived_public(public_receipt(m),recall_public_evidence=recall,check_context=check)
    assert r["status"]=="COMPOSITION_UNAVAILABLE" and r["text"] is None


def test_explicit_uia_consumer_reads_once_and_uses_moac(public_memory):
    from uia_chat_readonly import scan_explicit_concept
    m,index=public_memory
    before=dump(m)
    scanner=Mock(return_value=[dict(control_type="ButtonControl",rect=(10,10,40,40),
        name="PRIVATE_UI_LABEL",value="PRIVATE_VALUE",is_offscreen=False)])
    r=scan_explicit_concept(7,912345,"button",scanner=scanner,provider_available=True,
        index=index,check_active=lambda:None,scope_allowed=lambda:True,
        inspector=lambda h:dict(hwnd=h,pid=912345,started=1.,rect=(0,0,100,100)),
        clock=lambda:11.)
    assert r["status"]=="PERCEPTUAL_CONCEPT_READY"
    assert r["structural_verified"] and r["scene_observations"]==1 and r["inference_calls"]==0
    assert "controle de interface" in r["reply"] and r["source_urls"]==["https://pt.wikipedia.org/?oldid=12345"]
    scanner.assert_called_once_with(7,max_controls=100,include_sensitive=False)
    assert "PRIVATE" not in repr(r) and not r["action_authorized"] and r["semantic_learning_blocked"]
    assert dump(m)==before


@pytest.mark.parametrize("mode,status",[("duplicate","TARGET_AMBIGUOUS"),("missing","ELEMENT_UNAVAILABLE"),
    ("scope","CONTEXT_OR_MEMORY_UNAVAILABLE"),("expired","CONTEXT_OR_MEMORY_UNAVAILABLE")])
def test_explicit_uia_consumer_abstains(public_memory,mode,status):
    from uia_chat_readonly import scan_explicit_concept
    _,index=public_memory
    row=dict(control_type="ButtonControl",rect=(10,10,40,40),name="PRIVATE_UI_LABEL",is_offscreen=False)
    rows=[row,row] if mode=="duplicate" else [dict(row,control_type="EditControl")] if mode=="missing" else [row]
    scanner=Mock(return_value=rows)
    times=iter([10.,16.])
    r=scan_explicit_concept(7,912345,"button",scanner=scanner,provider_available=True,
        index=index,check_active=lambda:None,scope_allowed=lambda:mode!="scope",
        inspector=lambda h:dict(hwnd=h,pid=912345,started=1.,rect=(0,0,100,100)),
        clock=(lambda:next(times)) if mode=="expired" else lambda:11.)
    assert r["status"]==status and not r["action_authorized"]
    assert "controle de interface" not in r["reply"] and "PRIVATE" not in repr(r)
    if mode=="scope":scanner.assert_not_called()


def kernel_handler():
    """Execute the exact checked-in handler, without importing GUI/Win32.
    Same contract-test pattern as test_kernel_k05a_visual_routing.
    This is not a full BrainnetBridge import or send_command integration.
    """
    import ast
    import os
    import re
    from pathlib import Path
    path=Path(__file__).with_name("BRAINNET.py")
    tree=ast.parse(path.read_text(encoding="utf-8-sig"))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="BrainnetBridge")
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="_manual_capability_command")
    namespace={"os":os,"re":re}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),"exec"),namespace)
    return namespace[fn.name]


def test_kernel_explicit_concept_default_disabled(monkeypatch):
    from types import SimpleNamespace
    eye=Mock()
    b=SimpleNamespace(_kernel=SimpleNamespace(eye=eye))
    monkeypatch.delenv("BRAINNET_UI_SCENE_OBSERVE",raising=False)
    cmd="/uia scan 7 912345 conceito button"
    r=kernel_handler()(b,cmd,cmd)
    assert r["status"]=="DISABLED"
    eye.scan_uia_properties.assert_not_called()


@pytest.mark.parametrize("mode,status",[("ready","PERCEPTUAL_CONCEPT_READY"),
    ("scope_changed","CONTEXT_OR_MEMORY_UNAVAILABLE"),
    ("inactive","CONTEXT_OR_MEMORY_UNAVAILABLE"),
    ("missing_memory","MEMORY_UNAVAILABLE")])
def test_kernel_explicit_concept_calls_existing_modules(public_memory,monkeypatch,tmp_path,mode,status):
    from adaptive_resource_controller import current_task_budget
    from types import SimpleNamespace,ModuleType
    import sys
    import workspace_chat_archive as archive
    import uia_chat_readonly
    m,_=public_memory
    before=dump(m)
    state={"active":True}
    b=SimpleNamespace(_active_workspace_chat="task-a")
    def scan(*args,**kwargs):
        if mode=="scope_changed":b._active_workspace_chat="task-b"
        if mode=="inactive":state["active"]=False
        return [dict(control_type="ButtonControl",rect=(10,10,40,40),name="PRIVATE_FIXTURE",is_offscreen=False)]
    scanner=Mock(side_effect=scan)
    memory=SimpleNamespace(db_path=str(tmp_path/"absent.db")) if mode=="missing_memory" else m
    b._kernel=SimpleNamespace(eye=SimpleNamespace(scan_uia_properties=scanner),_kiwix_hmem=memory)
    monkeypatch.setenv("BRAINNET_UI_SCENE_OBSERVE","1")
    monkeypatch.setattr(archive,"concept_scope_available",lambda s:s=="task-a")
    # Only the native provider availability flag is substituted. The
    # scanner, native inspector and task context are simulated; all graph,
    # SQLite retrieval and MOAC realization modules are real.
    provider=ModuleType("perception_eye")
    provider.HAS_UIA_NATIVE=True
    monkeypatch.setitem(sys.modules,"perception_eye",provider)
    monkeypatch.setattr(uia_chat_readonly,"inspect_window",
        lambda h:dict(hwnd=h,pid=912345,started=1.,rect=(0,0,100,100)))
    def check():
        if not state["active"]:raise RuntimeError("inactive")
    token=current_task_budget.set(SimpleNamespace(check_active=check))
    try:
        cmd="/uia scan 7 912345 conceito button"
        r=kernel_handler()(b,cmd,cmd)
        # The existing scanner may reject the observation at its own
        # boundary before the consumer reaches its final context guard.
        if mode in ("scope_changed","inactive"):
            assert r["status"] in (status,"UNAVAILABLE")
        else:
            assert r["status"]==status
        assert r["semantic_learning_blocked"] and not r["action_authorized"]
        if mode=="ready":
            assert r["inference_calls"]==0 and r["structural_verified"]
            assert "controle de interface" in r["reply"]
        else:
            assert "controle de interface" not in r["reply"]
        if mode=="missing_memory":
            scanner.assert_not_called()
            assert not (tmp_path/"absent.db").exists()
        else:
            scanner.assert_called_once_with(7,max_controls=100,include_sensitive=False)
        assert "PRIVATE_FIXTURE" not in repr(r)
        assert dump(m)==before
    finally:
        current_task_budget.reset(token)


@pytest.mark.parametrize("offscreen,rect",[
    (True,(10,10,40,40)),(None,(10,10,40,40)),
    (0,(10,10,40,40)),(False,(110,10,140,40)),
    (False,(-40,10,0,40)),(False,(10,100,40,120)),
])
def test_unconfirmed_visibility_does_not_reach_memory(public_memory,offscreen,rect):
    from uia_chat_readonly import scan_explicit_concept
    m,index=public_memory
    before=dump(m)
    index=Mock(wraps=index)
    index.read_only=True
    scanner=Mock(return_value=[dict(control_type="ButtonControl",
        rect=rect,is_offscreen=offscreen,name="PRIVATE_FIXTURE")])
    r=scan_explicit_concept(7,912345,"button",scanner=scanner,
        provider_available=True,index=index,check_active=lambda:None,
        scope_allowed=lambda:True,inspector=lambda h:dict(hwnd=h,pid=912345,
        started=1.,rect=(0,0,100,100)),clock=lambda:11.)
    assert r["status"]=="ELEMENT_VISIBILITY_UNCONFIRMED"
    index.recall_evidenced.assert_not_called()
    index.recall_public_evidence.assert_not_called()
    assert not r["action_authorized"] and r["semantic_learning_blocked"]
    assert "PRIVATE_FIXTURE" not in repr(r) and dump(m)==before


def test_partial_overlap_retains_concept_candidate(public_memory):
    from uia_chat_readonly import scan_explicit_concept
    _,index=public_memory
    scanner=Mock(return_value=[dict(control_type="ButtonControl",
        rect=(-10,10,10,40),is_offscreen=False)])
    r=scan_explicit_concept(7,912345,"button",scanner=scanner,
        provider_available=True,index=index,check_active=lambda:None,
        scope_allowed=lambda:True,inspector=lambda h:dict(hwnd=h,pid=912345,
        started=1.,rect=(0,0,100,100)),clock=lambda:11.)
    assert r["status"]=="PERCEPTUAL_CONCEPT_READY"
    assert not r["action_authorized"]


@pytest.mark.parametrize('boundary',['initial','scan','inspect_after'])
def test_explicit_uia_read_discards_cancelled_task(boundary):
    import time
    from threading import Event
    from adaptive_resource_controller import current_task_budget,SharedTaskBudget,ExecutionLimits
    from uia_chat_readonly import scan_explicit_window
    cancel=Event()
    budget=SharedTaskBudget('uia-fixture','BALANCED',time.monotonic()+60,cancel,
                            ExecutionLimits(1,0,0,0))
    if boundary=='initial':cancel.set()
    calls=[]
    def inspect(hwnd):
        calls.append(hwnd)
        if boundary=='inspect_after' and len(calls)==2:cancel.set()
        return dict(hwnd=7,pid=912345,started=1.,rect=(0,0,100,100))
    def scan(*a,**kw):
        if boundary=='scan':cancel.set()
        return [dict(control_type='ButtonControl',rect=(10,10,40,40),name='PRIVATE_FIXTURE')]
    scanner=Mock(side_effect=scan)
    token=current_task_budget.set(budget)
    try:
        r=scan_explicit_window(7,912345,scanner=scanner,provider_available=True,
                               inspector=inspect,keep_rows=True)
        assert r['status']=='UNAVAILABLE' and r['examples']==[] and r['types']==[]
        assert 'rows' not in r and '_window_binding' not in r
        assert not r['execution_authorized'] and 'PRIVATE_FIXTURE' not in repr(r)
        if boundary=='initial':
            scanner.assert_not_called()
            assert calls==[]
        if boundary=='scan':assert calls==[7]
    finally:current_task_budget.reset(token)


def test_uia_native_binding_does_not_alias_mutable_inspector():
    from uia_chat_readonly import scan_explicit_window
    window=dict(hwnd=7,pid=912345,started=1.,rect=[0,0,100,100])
    def scan(*a,**kw):
        window['rect'][2]=120
        return [dict(control_type='ButtonControl',rect=(10,10,40,40))]
    r=scan_explicit_window(7,912345,scanner=scan,provider_available=True,
                           inspector=lambda h:window,keep_rows=True)
    assert r['status']=='CONTEXT_CHANGED' and 'rows' not in r


@pytest.mark.parametrize('changed',[False,True])
def test_world_consumer_reuses_native_geometry_and_rechecks_after_classification(changed,monkeypatch):
    import ui_world_model as world
    window=dict(hwnd=7,pid=912345,started=1.,rect=(0,0,100,100))
    original=world.interpret_ui_world
    def interpret(**kw):
        assert kw['frame']['window_rect']==(0,0,100,100)
        assert kw['app']['process_started']==1.
        result=original(**kw)
        if changed:window['started']=2.
        return result
    monkeypatch.setattr(world,'interpret_ui_world',interpret)
    scanner=Mock(return_value=[dict(control_type='ButtonControl',rect=(10,10,40,40),
                                   name='PRIVATE_FIXTURE',is_offscreen=False)])
    r=world.observe_explicit_window_world(7,912345,scanner=scanner,
        provider_available=True,inspector=lambda h:window,process_name='fixture.exe')
    assert not r['action_authorized'] and '_window_binding' not in r and 'rows' not in r
    assert 'PRIVATE_FIXTURE' not in r['reply']
    scanner.assert_called_once_with(7,max_controls=100,include_sensitive=False)
    if changed:assert r['status']=='CONTEXT_CHANGED' and 'graph' not in r
    else:assert 'graph' in r and r['status'] in ('OBSERVED','INCONCLUSIVE')


@pytest.mark.parametrize("bad_field",["hwnd","pid"])
def test_concept_reader_refuses_noncanonical_native_identity(public_memory,bad_field):
    import os
    from uia_chat_readonly import scan_explicit_concept
    _,index=public_memory
    pid=1 if os.getpid()!=1 else 2
    binding=dict(hwnd=7,pid=pid,started=1.,rect=(0,0,100,100))
    binding[bad_field]=float(binding[bad_field])
    scanner=Mock(side_effect=AssertionError("invalid identity must not scan"))
    r=scan_explicit_concept(7,pid,"button",scanner=scanner,provider_available=True,
        index=index,check_active=lambda:None,scope_allowed=lambda:True,
        inspector=lambda _:binding,clock=lambda:11.)
    assert r["status"]=="CONTEXT_OR_MEMORY_UNAVAILABLE",r
    assert not r["action_authorized"] and not r.get("source_urls")
    scanner.assert_not_called()


def test_concept_reader_expired_initial_inspection_does_not_scan(public_memory):
    import os
    from uia_chat_readonly import scan_explicit_concept
    _,index=public_memory
    pid=1 if os.getpid()!=1 else 2
    now=[10.]
    def inspect(hwnd):
        now[0]=16.
        return dict(hwnd=hwnd,pid=pid,started=1.,rect=(0,0,100,100))
    scanner=Mock(side_effect=AssertionError("expired observation must not scan"))
    r=scan_explicit_concept(7,pid,"button",scanner=scanner,provider_available=True,
        index=index,check_active=lambda:None,scope_allowed=lambda:True,
        inspector=inspect,clock=lambda:now[0])
    assert r["status"]=="CONTEXT_OR_MEMORY_UNAVAILABLE",r
    assert not r["action_authorized"] and not r.get("source_urls")
    scanner.assert_not_called()


def test_concept_reader_uses_shared_clock_during_scan(public_memory):
    import os
    from uia_chat_readonly import scan_explicit_concept
    m,index=public_memory
    before=dump(m)
    pid=1 if os.getpid()!=1 else 2
    now=[10.]
    def scan(*args,**kwargs):
        now[0]=16.
        return [dict(control_type="ButtonControl",rect=(10,10,40,40),is_offscreen=False)]
    r=scan_explicit_concept(7,pid,"button",scanner=scan,provider_available=True,
        index=index,check_active=lambda:None,scope_allowed=lambda:True,
        inspector=lambda h:dict(hwnd=h,pid=pid,started=1.,rect=(0,0,100,100)),
        clock=lambda:now[0])
    assert r["status"]=="OBSERVATION_EXPIRED",r
    assert not r["action_authorized"] and not r.get("source_urls")
    assert dump(m)==before


@pytest.mark.parametrize("mode",["absent","different_hwnd","different_pid"])
def test_concept_reader_reports_native_context_loss_without_scan(public_memory,mode):
    import os
    from uia_chat_readonly import scan_explicit_concept
    m,index=public_memory
    before=dump(m)
    pid=1 if os.getpid()!=1 else 2
    binding=dict(hwnd=7,pid=pid,started=1.,rect=(0,0,100,100))
    if mode=="absent":
        binding=None
    elif mode=="different_hwnd":
        binding["hwnd"]=8
    else:
        binding["pid"]=pid+1
    scanner=Mock(side_effect=AssertionError("lost context must not scan"))
    r=scan_explicit_concept(7,pid,"button",scanner=scanner,provider_available=True,
        index=index,check_active=lambda:None,scope_allowed=lambda:True,
        inspector=lambda _:binding,clock=lambda:11.)
    assert r["status"]=="CONTEXT_CHANGED",r
    assert not r["action_authorized"] and not r["dispatched"]
    assert not r.get("source_urls") and "controle de interface" not in r["reply"]
    scanner.assert_not_called()
    assert dump(m)==before


@pytest.mark.parametrize("change",["absent","process_lifetime","geometry"])
def test_concept_reader_preserves_confirmed_loss_during_acquisition(public_memory,change):
    import os
    from uia_chat_readonly import scan_explicit_concept
    m,index=public_memory
    before=dump(m)
    index=Mock(wraps=index)
    index.read_only=True
    pid=1 if os.getpid()!=1 else 2
    state=dict(binding=dict(hwnd=7,pid=pid,started=1.,rect=(0,0,100,100)))
    def scan(*args,**kwargs):
        if change=="absent":
            state["binding"]=None
        elif change=="process_lifetime":
            state["binding"]["started"]=2.
        else:
            state["binding"]["rect"]=(0,0,120,100)
        return [dict(control_type="ButtonControl",rect=(10,10,40,40),is_offscreen=False)]
    scanner=Mock(side_effect=scan)
    r=scan_explicit_concept(7,pid,"button",scanner=scanner,provider_available=True,
        index=index,check_active=lambda:None,scope_allowed=lambda:True,
        inspector=lambda _:state["binding"],clock=lambda:11.)
    assert r["status"]=="CONTEXT_CHANGED",r
    assert not r["action_authorized"] and not r["dispatched"]
    assert not r.get("source_urls") and "controle de interface" not in r["reply"]
    scanner.assert_called_once_with(7,max_controls=100,include_sensitive=False)
    index.recall_evidenced.assert_not_called()
    index.recall_public_evidence.assert_not_called()
    assert dump(m)==before
