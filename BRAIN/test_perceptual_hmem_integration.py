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
