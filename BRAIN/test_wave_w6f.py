"""W6f host-contract regression. No native input, hardware, GUI or model calls."""
import asyncio
from threading import Event, Thread
from time import monotonic
from types import SimpleNamespace

import pytest
from temporal_evidence import TemporalEvidence, observe_memory
from wave_concurrency import record_inference_intervals
from wave_expression_action import expression_delivery, observe_authorized_worker, verification_call
from wave_auxiliary_budget import WaveAuxiliaryBudget


def owner_for(bus):
    return SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=bus)))


def overlap(snapshot, a, b):
    return next((p['overlap_ms'] for p in snapshot['concurrency']['pairs']
                 if {p['a'], p['b']} == {a, b}), 0.)


def test_shared_receipts_during_action_and_inference():
    bus=TemporalEvidence(); owner=owner_for(bus)
    entered=Event(); release=Event(); finished=[]

    class Worker:
        temporal_observer=staticmethod(bus.publish)

        @observe_authorized_worker
        async def run(self, item):
            entered.set()
            assert await asyncio.to_thread(release.wait, 2.)
            return 'controlled result'

    class Recall:
        temporal_observer=staticmethod(bus.publish)

        @observe_memory('hmem_recall', callback=True)
        def read(self):
            return {'private': 'fixture-only'}

    def execute():
        finished.append(asyncio.run(Worker().run(SimpleNamespace(action='mouse_move'))))

    started=monotonic(); thread=Thread(target=execute)
    thread.start()
    try:
        assert entered.wait(2.)
        a=monotonic()
        assert bus.publish('spatial','OBSERVED',a,monotonic())
        a=monotonic()
        assert bus.publish('audio_output','OBSERVED',a,monotonic())
        assert Recall().read()['private']=='fixture-only'
        assert expression_delivery(owner,'aios:stream',
            {'source':'HTTPInferenceBackend','state':'STREAMING','text':'fixture-only'},
            lambda:'delivered')=='delivered'
    finally:
        release.set(); thread.join(3.)
    assert not thread.is_alive() and finished==['controlled result']
    end=monotonic()
    budget=SimpleNamespace(snapshot=lambda:{'operations':{'fixture-only':{
        'kind':'inference','status':'FINISHED','started':started,'elapsed_s':end-started}}})
    record_inference_intervals(owner,budget)
    snap=bus.snapshot()
    for source in ('spatial','audio_output','hmem_recall','host_expression','host_action','host_inference'):
        assert snap['channels'][source]['accepted']==1
    assert overlap(snap,'expression','action_worker')>0
    assert overlap(snap,'memory','action_worker')>0
    for source in ('spatial','audio_output'):
        assert snap['perceptual_continuity']['sources'][source]['acquired_and_delivered']==1
    assert 'fixture-only' not in repr(snap)
    assert not snap['concurrency']['same_task_overlap_verified']
    assert not snap['concurrency']['parallel_execution_verified']
    assert not snap['action_authorized']


def test_negative_verification_is_not_success():
    bus=TemporalEvidence(); owner=owner_for(bus)
    verdict=(0,'fixture-only')
    assert verification_call(owner,lambda:verdict) is verdict
    snap=bus.snapshot()
    assert snap['channels']['host_verification']['status']=='COMPLETED'
    assert not snap['concurrency']['goal_effect_verified']
    assert 'fixture-only' not in repr(snap)


def test_worker_cancel_does_not_stop_receipts_or_expression():
    bus=TemporalEvidence(); owner=owner_for(bus)
    async def scenario():
        entered=asyncio.Event()
        class Worker:
            temporal_observer=staticmethod(bus.publish)
            @observe_authorized_worker
            async def run(self,item):
                entered.set(); await asyncio.Event().wait()
        pending=asyncio.create_task(Worker().run(SimpleNamespace(action='click')))
        await asyncio.wait_for(entered.wait(),2.)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        a=monotonic(); assert bus.publish('spatial','OBSERVED',a,monotonic())
        assert expression_delivery(owner,'aios:stream',
            {'source':'MOACVehicle','state':'STREAMING'},lambda:7)==7
    asyncio.run(scenario())
    snap=bus.snapshot()
    assert snap['channels']['host_action']['status']=='CANCELLED'
    assert snap['channels']['spatial']['status']=='OBSERVED'
    assert snap['channels']['host_expression']['status']=='COMPLETED'
    assert not snap['concurrency']['goal_effect_verified']


def test_contention_drops_diagnostics_not_primary_work():
    bus=TemporalEvidence(); owner=owner_for(bus)
    gate=WaveAuxiliaryBudget(task_reader=lambda:None,receipt_reader=lambda:{'state':'CRITICAL'})
    with bus._lock:
        assert expression_delivery(owner,'aios:stream',
            {'source':'MOACMemory','state':'STREAMING'},lambda:17)==17
        assert verification_call(owner,lambda:23)==23
        assert gate.session().run(lambda:pytest.fail('pressure gate failed')) is None
    snap=bus.snapshot()
    assert snap['channels']['host_expression']['accepted']==0
    assert snap['channels']['host_verification']['accepted']==0
    assert gate.snapshot()['counts']['pressure']==1
    assert not snap['action_authorized']


def test_out_of_order_receipts_and_capacity_are_explicit_limits():
    bus=TemporalEvidence(clock=lambda:20.,capacity=2)
    assert bus.publish('host_expression','COMPLETED',10.,12.)
    assert not bus.publish('host_expression','COMPLETED',9.,11.)
    assert bus.publish('host_expression','COMPLETED',12.,13.)
    assert bus.publish('host_expression','COMPLETED',13.,14.)
    snap=bus.snapshot(); channel=snap['channels']['host_expression']
    assert (channel['accepted'],channel['rejected'],channel['evicted'])==(3,1,1)
    assert snap['concurrency']['groups']['expression']['intervals']==2
    assert snap['concurrency']['completed_intervals_only']
    assert not snap['concurrency']['same_task_overlap_verified']


def test_partial_inference_and_delayed_sensor_do_not_establish_continuity():
    now=[10.]; bus=TemporalEvidence(clock=lambda:now[0])
    assert bus.publish('spatial','OBSERVED',8.,9.)
    now[0]=11.
    assert bus.publish('host_inference','PARTIAL',9.,11.)
    assert bus.snapshot()['perceptual_continuity']['status']=='NO_CONFIRMED_HOST_INTERVAL'
    now[0]=12.
    assert bus.publish('host_inference','COMPLETED',9.,12.)
    snap=bus.snapshot()['perceptual_continuity']
    assert snap['sources']['spatial']['receipts']==1
    assert snap['sources']['spatial']['acquired_and_delivered']==0
    assert not snap['physical_parallelism_verified']
