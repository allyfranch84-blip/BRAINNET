import json
import numpy as np
from active_wave_field import ActiveWaveField
from wave_scope import ScopedWaveField, indexed_task, wave_origin


def test_profiles_sum_to_composite_and_decay():
    now=[10.]
    f=ActiveWaveField(clock=lambda:now[0])
    f.ingest('binding',np.ones(10),sequence=1,captured_at=10.)
    f.ingest('bundling',1j*np.ones(10),sequence=2,captured_at=10.)
    s=f.snapshot(samples=4)
    for k in ('real','imag'):
        np.testing.assert_allclose(np.sum([c[k] for c in s['channels']],axis=0),s['field'][k],atol=1e-7)
    now[0]+=2
    assert abs(f.snapshot()['channels'][0]['rms']-.1)<1e-7
    now[0]+=12
    assert f.snapshot()['field'] is None


def test_projection_is_one_task_and_no_ids():
    now=[10.];f=ScopedWaveField(clock=lambda:now[0])
    with indexed_task('private-old'):
        with wave_origin('hmem'): f.observe('binding',np.ones(8))
    now[0]+=1
    with indexed_task('private-new'):
        with wave_origin('vision'): f.observe('binding',np.ones(8))
        with wave_origin('reasoning'): f.observe('binding',np.ones(8))
    s=f.latest_projection()
    assert [p['producer'] for p in s['producers']]==['reasoning','vision']
    assert s['harmonics'][0]['energy_fraction'] > .999
    assert s['compression']['relative_error']<1e-6
    assert 'private' not in json.dumps(s,allow_nan=False)
    now[0]+=13
    assert f.latest_projection()['status']=='EMPTY'


def test_monitor_snapshot_contract():
    from waves import WaveMonitor
    m=WaveMonitor(clock=lambda:10.)
    with indexed_task('task'):
        with wave_origin('vision'): m.observe('binding',np.ones(8))
        with wave_origin('reasoning'): m.observe('bundling',np.ones(8))
    s=m.snapshot()
    assert s['scoped_projection']['status']=='EXPERIMENTAL'
    assert len(s['active']['channels'])==2
    assert s['active']['field']['rms'] > 0
    assert m.multipolar_probe(task_id='task',modes=1)['status']=='EXPERIMENTAL'
    json.dumps(s,allow_nan=False)
