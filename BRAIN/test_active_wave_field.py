import json
import numpy as np
import pytest
from active_wave_field import ActiveWaveField


@pytest.fixture
def context():
    now = [10.0]
    return now, ActiveWaveField(clock=lambda: now[0])


def put(field, now, op, v, seq):
    return field.ingest(op, v, sequence=seq, captured_at=now[0])


def test_decay_without_new_events(context):
    now, f = context
    assert put(f, now, 'binding', np.ones(8), 1)
    before = f.snapshot()
    now[0] += 2
    after = f.snapshot()
    assert after['channels'][0]['activation'] == .5
    assert after['field']['rms'] == pytest.approx(before['field']['rms']/2)
    now[0] += 11
    assert f.snapshot()['status'] == 'EMPTY'
    assert f.snapshot()['retained_bytes'] == 0


def test_interference_and_correlation(context):
    now, f = context
    v = np.ones(16, dtype=np.complex64)
    assert put(f, now, 'binding', v, 1)
    assert put(f, now, 'unbinding', -v, 2)
    s = f.snapshot()
    assert s['associations'][0]['cosine'] == pytest.approx(-1)
    assert s['field']['rms'] == pytest.approx(0)
    assert len(s['field']['real']) == 16
    assert not s['action_authorized']
    json.dumps(s, allow_nan=False)


def test_association_baseline_and_recency(context):
    now, f = context
    q = np.ones(4)
    assert put(f, now, 'binding', q, 1)
    now[0] += 4
    assert put(f, now, 'bundling', np.array([1, 1, 1, -1]), 2)
    rows = f.rank(q)
    assert rows[0]['operation'] == 'bundling'
    assert max(rows, key=lambda x: x['cosine'])['operation'] == 'binding'
    assert rows[0]['weighted_score'] == pytest.approx(.5)
    assert rows[1]['weighted_score'] == pytest.approx(.25)


def test_reject_invalid_and_old(context):
    now, f = context
    assert not put(f, now, 'unknown', np.ones(8), 1)
    assert not put(f, now, 'binding', np.zeros(8), 1)
    assert not put(f, now, 'binding', np.array([np.nan]), 1)
    assert not put(f, now, 'binding', np.ones(16385), 1)
    assert put(f, now, 'binding', np.ones(8), 1)
    assert not put(f, now, 'bundling', np.ones(9), 2)
    assert not put(f, now, 'bundling', np.ones(8), 1)
    assert not f.ingest('binding', np.ones(8), sequence=2, captured_at=9.0)
    assert f.snapshot()['sequence'] == 1


def test_copy_and_fixed_memory(context):
    now, f = context
    v = np.ones(10000, dtype=np.complex64)
    assert put(f, now, 'binding', v, 1)
    v[:] = 0
    assert f.snapshot()['field']['rms'] == pytest.approx(.2)
    for seq in range(2, 20):
        assert put(f, now, 'binding', np.ones(10000), seq)
    s = f.snapshot()
    assert s['retained_bytes'] == 80000
    assert len(s['channels']) == 1
    assert len(s['field']['real']) == 96


def test_nonblocking_ingest(context):
    now, f = context
    with f._lock:
        assert not put(f, now, 'binding', np.ones(4), 1)
    assert f.snapshot()['status'] == 'EMPTY'


def test_snapshot_without_math_exp2_keeps_vision_and_field(monkeypatch):
    import math
    from waves import WaveMonitor
    monkeypatch.delattr(math,'exp2',raising=False)
    now=[10.]
    monitor=WaveMonitor(clock=lambda:now[0])
    monitor.observe('binding',np.ones(32,dtype=complex))
    now[0]+=2
    monitor.temporal.publish('visual_peripheral','CHANGED',11.9,12.,
                             metrics={'activation':.7,'target_fps':4.})
    snapshot=monitor.snapshot()
    assert snapshot['active']['channels'][0]['activation']==pytest.approx(.5)
    assert snapshot['temporal']['channels']['visual_peripheral']['metrics']['activation']==.7
    json.dumps(snapshot,allow_nan=False)
