from types import SimpleNamespace
from threading import Lock, Thread, Event
import pytest
from temporal_evidence import TemporalEvidence
from wave_concurrency import observe_command, runtime_activity


def test_union_overlap_and_clipping():
    b=TemporalEvidence(clock=lambda:40.)
    b.publish('spatial','OBSERVED',5.,15.)
    b.publish('uia','OBSERVED',12.,20.)
    b.publish('moac','OBSERVED',14.,18.)
    b.publish('host_command','COMPLETED',13.,19.)
    r=b.snapshot()['concurrency']
    assert r['groups']['perception']['covered_ms']==10000
    assert r['multi_group_ms']==6000
    assert r['peak_groups']==3
    assert next(p for p in r['pairs'] if p['a']=='perception' and p['b']=='memory')['overlap_ms']==4000
    assert not r['parallel_execution_verified'] and r['command_is_envelope']


def test_touching_zero_and_expiration():
    now=[40.];b=TemporalEvidence(clock=lambda:now[0])
    b.publish('spatial','OBSERVED',30.,31.)
    b.publish('motor','FAILED',31.,32.)
    b.publish('microphone','CAPTURED',32.,32.)
    r=b.snapshot()['concurrency']
    assert r['peak_groups']==1 and r['pairs']==[] and r['groups']['audio']['covered_ms']==0
    assert r['groups']['motor']['covered_ms']==1000
    now[0]=71.
    assert b.snapshot()['concurrency']['status']=='EMPTY'


def test_wrapper_returns_and_preserves_exception():
    b=TemporalEvidence(); kernel=SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=b)))
    class Host:
        _kernel=kernel
        @observe_command
        def command(self,v):
            if v is None: raise RuntimeError('original')
            return v
    h=Host(); token=object(); assert h.command(token) is token
    with pytest.raises(RuntimeError,match='original'): h.command(None)
    assert b.snapshot()['channels']['host_command']['accepted']==2
    assert b.snapshot()['channels']['host_command']['status']=='FAILED'


def test_actual_thread_overlap():
    b=TemporalEvidence(); go=Event(); entered=Event()
    kernel=SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=b)))
    class Host:
        _kernel=kernel
        @observe_command
        def command(self):
            entered.set();assert go.wait(2.)
    t=Thread(target=Host().command);t.start()
    assert entered.wait(2.)
    from time import monotonic
    a=monotonic(); b.publish('uia','OBSERVED',a,monotonic()); go.set();t.join(2.)
    assert not t.is_alive()
    assert b.snapshot()['concurrency']['multi_group_ms']>0


def test_runtime_counts_and_nonblocking_registry():
    lock=Lock(); kernel=SimpleNamespace(_runtime_task_lock=lock,_runtime_tasks={'private':object()},
                                       bridge=SimpleNamespace(_workers=[SimpleNamespace(done=lambda:False)]))
    r=runtime_activity(kernel,object())
    assert r['registered_tasks']==1 and r['actuator_workers']==1 and 'private' not in repr(r)
    with lock:
        assert runtime_activity(kernel,object())['registered_tasks'] is None



def test_peripheral_continuity_during_completed_inference():
    b=TemporalEvidence(clock=lambda:10.)
    b.publish('host_inference','COMPLETED',8.,9.9)
    # A normal publish at clock 10 cannot establish delivery during an
    # earlier completed interval; use the real receipt clock sequence.
    now=[8.5];b=TemporalEvidence(clock=lambda:now[0])
    b.publish('visual_peripheral','BASELINE',8.1,8.4)
    now[0]=9.0
    b.publish('visual_peripheral','STABLE',8.6,8.9)
    now[0]=10.
    b.publish('host_inference','COMPLETED',8.,9.9)
    p=b.snapshot()['perceptual_continuity']
    assert p['sources']['visual_peripheral']['acquired_and_delivered']==2
    assert p['sources']['visual_roi']['acquired_and_delivered']==0
    assert not p['physical_parallelism_verified']
