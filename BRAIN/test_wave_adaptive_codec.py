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


def test_turboquant_fhrr_packed_payload_and_metrics():
    from wave_adaptive_codec import turboquant_fhrr_probe
    rng=np.random.default_rng(19)
    a=np.exp(1j*rng.uniform(-np.pi,np.pi,(8,10000))).astype(np.complex64)
    r=turboquant_fhrr_probe(a[0],a)
    assert r['original_bytes']==640000
    assert r['turboquant_payload_bytes']==8*313*32
    assert r['phase3_payload_bytes']==8*3750
    assert r['turboquant']['top_changed'] is False
    assert r['phase3']['top_changed'] is False
    assert r['turboquant']['max_score_delta']<.25
    assert not r['production_result_changed'] and not r['kv_replaced']
    json.dumps(r,allow_nan=False)


def test_turboquant_odd_dimensions_and_scope(monkeypatch):
    from wave_adaptive_codec import turboquant_fhrr_probe
    a=np.exp(1j*np.arange(35)[None,:]*np.arange(1,5)[:,None]).astype(np.complex64)
    r=turboquant_fhrr_probe(a[0],a)
    assert r['turboquant_payload_bytes']==4*2*32
    assert r['phase3_payload_bytes']==4*14
    with pytest.raises(ValueError):
        turboquant_fhrr_probe(a[0],a*2)
    monkeypatch.setenv('BRAINNET_TURBOQUANT_SHADOW','1')
    s=ShadowCompression(clock=lambda:10.)
    s.compare(a[0],a,lambda q,v:np.vdot(q,v).real/35)
    receipt=s.snapshot()['latest']['turboquant_fhrr']
    assert receipt['status']=='SHADOW_ONLY' and not receipt['action_authorized']


def test_reusable_turboquant_packet_score_and_validation():
    from wave_adaptive_codec import TurboQuantFHRR
    rng=np.random.default_rng(23)
    a=np.exp(1j*rng.uniform(-np.pi,np.pi,(4,10000))).astype(np.complex64)
    codec=TurboQuantFHRR(10000)
    packets=[codec.pack(v) for v in a]
    assert all(isinstance(p,bytes) and len(p)==10016 for p in packets)
    q=codec.prepare_query(a[0])
    scores=np.array([codec.score(p,q) for p in packets])
    exact=np.real(a@a[0].conj())/10000
    assert scores.argmax()==0 and np.max(np.abs(scores-exact))<.25
    assert codec.transform_bytes==65568
    with pytest.raises(ValueError):codec.score(packets[0][:-1],q)
    with pytest.raises(ValueError):codec.pack(a[0]*2)
    bad=bytearray(packets[0]); bad[-4:]=np.float32(np.nan).tobytes()
    with pytest.raises(ValueError):codec.score(bytes(bad),q)


def test_phase8_fidelity_odd_shape_and_nonunit_fallback():
    from wave_adaptive_codec import compress_phase8
    rng=np.random.default_rng(123)
    a=np.exp(1j*rng.uniform(-np.pi,np.pi,(4,10001))).astype(np.complex64)
    p,m=compress_phase8(a)
    assert p.codec=='phase8' and p.payload_bytes==40004
    assert p.payload_bytes*8==a.nbytes
    assert m['max_relative_error']<=.015 and m['min_cosine']>=.9999
    b=restore(p)
    np.testing.assert_allclose(np.abs(b),1,atol=1e-6)
    assert fidelity(a,b)[0]<=.015
    assert compress_phase8(a*2)[0].codec!='phase8'
    assert compress_phase8(np.zeros_like(a))[0].codec!='phase8'
    with pytest.raises(ValueError): restore(WavePacket(a.shape,(),p.payload[:-1],'phase8'))
    with pytest.raises(ValueError): restore(WavePacket(a.shape,(0,),p.payload,'phase8'))
