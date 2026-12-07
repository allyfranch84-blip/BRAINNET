import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from types import SimpleNamespace
from threading import Event
from time import monotonic
import pytest
from temporal_evidence import TemporalEvidence
from wave_expression_action import observe_authorized_worker, expression_delivery, verification_call
from wave_task_context import wave_task, current_wave_context, bind_wave_context, wave_context


def pair(snapshot, a, b):
    return next((p for p in snapshot['task_correlation']['pairs'] if {p['a'],p['b']} == {a,b}), None)


def test_separate_tasks_overlap_globally_not_by_context():
    bus = TemporalEvidence(clock=lambda:20.)
    @wave_task
    def first():
        bus.publish('host_expression','COMPLETED',10.,15.)
        bus.publish('spatial','OBSERVED',11.,12.)
    @wave_task
    def second():
        bus.publish('host_action','COMPLETED',11.,16.)
    first(); second()
    snap = bus.snapshot()
    assert snap['task_correlation']['contexts']==2
    assert snap['task_correlation']['unscoped_receipts']==1
    assert pair(snap,'expression','action_worker') is None
    assert any({p['a'],p['b']}=={'expression','action_worker'} for p in snap['concurrency']['pairs'])
    assert '_wave_context' not in json.dumps(snap)
    assert current_wave_context() is None


def test_same_context_and_nested_isolation():
    bus = TemporalEvidence(clock=lambda:20.)
    @wave_task
    def nested():
        bus.publish('host_verification','COMPLETED',11.,14.)
    @wave_task
    def outer():
        original=current_wave_context()
        bus.publish('host_expression','COMPLETED',10.,15.)
        nested()
        assert current_wave_context() is original
        bus.publish('host_action','COMPLETED',11.,16.)
    outer(); snap=bus.snapshot()
    assert pair(snap,'expression','action_worker')['sum_overlap_ms']==4000
    assert pair(snap,'expression','verification') is None
    assert not snap['task_correlation']['semantic_coherence_verified']


def test_context_passed_to_worker_and_restored_on_cancel():
    bus=TemporalEvidence(); entered=asyncio.Event(); release=asyncio.Event()
    @wave_task
    def capture(): return current_wave_context()
    key=capture()
    class Worker:
        temporal_observer=staticmethod(bus.publish)
        @observe_authorized_worker
        async def run(self,item):
            assert current_wave_context() is key
            entered.set(); await release.wait()
    async def scenario():
        task=asyncio.create_task(Worker().run(SimpleNamespace(action='click',wave_context=key)))
        await asyncio.wait_for(entered.wait(),2.)
        owner=SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=bus)))
        with wave_context(key):
            expression_delivery(owner,'aios:stream',{'source':'MOACMemory','state':'STREAMING'},lambda:None)
        task.cancel()
        with pytest.raises(asyncio.CancelledError): await task
        assert current_wave_context() is None
    asyncio.run(scenario()); snap=bus.snapshot()
    assert snap['channels']['host_action']['status']=='CANCELLED'
    assert pair(snap,'expression','action_worker')['contexts']==1
    assert not snap['task_correlation']['action_authorized']


def test_executor_only_captures_diagnostic_context():
    other=ContextVar('private_authority_fixture',default=None)
    bus=TemporalEvidence(); owner=SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=bus)))
    @wave_task
    def command():
        key=current_wave_context()
        def verify():
            assert current_wave_context() is key and other.get() is None
            return (0,'negative')
        token=other.set('never-copy')
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert pool.submit(bind_wave_context(lambda:verification_call(owner,verify))).result(2)==(0,'negative')
                assert pool.submit(current_wave_context).result(2) is None
        finally: other.reset(token)
    command(); snap=bus.snapshot()
    assert snap['task_correlation']['scoped_receipts']==1
    assert not snap['task_correlation']['goal_effect_verified']


def test_invalid_context_expiration_and_bounded_retention():
    now=[20.]; bus=TemporalEvidence(clock=lambda:now[0],capacity=2)
    with wave_context('forged'):
        bus.publish('host_action','COMPLETED',10.,11.)
    @wave_task
    def emit(end): bus.publish('host_action','COMPLETED',end-1,end)
    emit(12.); emit(13.); emit(14.)
    snap=bus.snapshot()
    assert snap['task_correlation']['contexts']==2
    assert snap['channels']['host_action']['evicted']==2
    now[0]=45.
    assert bus.snapshot()['task_correlation']['status']=='NO_SCOPED_RECEIPTS'


def test_scope_reset_after_exception():
    @wave_task
    def command(): raise RuntimeError('original')
    with pytest.raises(RuntimeError,match='original'): command()
    assert current_wave_context() is None
