import json
import numpy as np
import pytest
from wave_adaptive_codec import compress,restore,fidelity,WavePacket,ShadowCompression


def test_identical_compress_and_nonprefix_modes():
    a=np.tile(np.exp(1j*np.arange(64)).astype(np.complex64),(8,1))
    a[1::2]*=-1
    p,m=compress(a)
    assert p.codec=='harmonic' and p.modes==(4,)
    assert p.payload_bytes==514
    np.testing.assert_allclose(restore(p),a,atol=1e-6)
    assert m['min_cosine']>=.999


def test_independent_and_weak_channel_preserved():
    a=np.eye(8,dtype=np.complex64)
    p,_=compress(a)
    assert p.codec=='raw' and restore(p).tobytes()==a.tobytes()
    a=np.ones((8,64),dtype=np.complex64);a[-1]=1e-6
    p,_=compress(a)
    err,cos=fidelity(a,restore(p))
    assert err<=.05 and cos>=.999


def test_zero_channel_no_leakage_and_invalid():
    a=np.zeros((4,16),dtype=np.complex64);a[0]=1
    p,_=compress(a)
    assert p.codec=='raw'
    assert np.array_equal(a,restore(p))
    with pytest.raises(ValueError): compress(a,max_error=.5)
    with pytest.raises(ValueError): restore(WavePacket((4,16),(9,),bytes(128),'harmonic'))
    with pytest.raises(ValueError): restore(WavePacket((4,16),(),b'x','raw'))


def test_shadow_metrics_only_and_throttle():
    s=ShadowCompression(clock=lambda:10.)
    a=np.ones((4,32),dtype=np.complex64)
    s.compare(a[0],a,lambda q,v:np.vdot(q,v).real)
    s.compare(a[0],a,lambda q,v:np.vdot(q,v).real)
    r=s.snapshot()
    assert r['counts']['compressed']==1 and r['counts']['skipped']==1
    assert not r['production_result_changed']
    assert r['latest']['encoded_bytes']<r['latest']['original_bytes']
    json.dumps(r,allow_nan=False)


def test_index_keeps_original_order_and_shadow_failure():
    from waves import WaveMonitor
    from situation_fhrr_index import SituationFHRRIndex,IndexedSnapshot
    class Engine:
        dim=8
        def __init__(self): self.wave_monitor=WaveMonitor(clock=lambda:10.)
        def text_to_hypervector(self,text): return np.ones(8,dtype=np.complex64)
        def similarity(self,q,v): return float(np.vdot(q,v).real)
    e=Engine(); i=SituationFHRRIndex(e,clock=lambda:10.)
    for sid in ('a','b'):
        i.put(IndexedSnapshot('task',sid,1.,'test',20.,'OBSERVED',{'target':sid}))
    r=i.search('task','query')
    assert [x['snapshot'].snapshot_id for x in r]==['a','b']
    assert e.wave_monitor.snapshot()['adaptive_codec']['counts']['compressed']==1
    def fail(*args): raise RuntimeError('shadow')
    e.wave_monitor.compression.compare=fail
    assert i.search('task','query')==r
