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



@pytest.mark.parametrize('bits',[1,2,3,4,6,8])
def test_dense_qfhrr_modular_algebra_and_packed_payload(bits):
    from qfhrr_core import DensePhaseQuantizer
    q=DensePhaseQuantizer(10003,bits)
    rng=np.random.default_rng(71)
    a=rng.integers(0,q.levels,q.dim,dtype=np.uint8)
    b=rng.integers(0,q.levels,q.dim,dtype=np.uint8)
    assert q.pack(a).__len__()==(q.dim*bits+7)//8
    np.testing.assert_array_equal(q.unpack(q.pack(a)),a)
    np.testing.assert_array_equal(q.unbind(q.bind(a,b),b),a)
    np.testing.assert_array_equal(q.permute(q.permute(a,7),-7),a)
    np.testing.assert_array_equal(q.bundle([a,a]),a)
    np.testing.assert_allclose(q.reconstruct(q.bind(a,b)),q.reconstruct(a)*q.reconstruct(b),atol=4e-7)
    assert abs(q.similarity(a,b)-float(np.vdot(q.reconstruct(a),q.reconstruct(b)).real/q.dim))<2e-6
    assert q.similarity(a,a)==pytest.approx(1.)
    zero=np.zeros(q.dim,dtype=np.uint8)
    np.testing.assert_array_equal(q.bind(a,zero),a)
    assert q.similarity(zero,zero)==1.
    if bits!=8 and q.dim*bits%8:
        raw=bytearray(q.pack(a));raw[-1]|=128
        with pytest.raises(ValueError):q.unpack(bytes(raw))


def test_dense_precision_gate_and_full_query_score():
    from qfhrr_core import DensePhaseQuantizer
    rng=np.random.default_rng(9)
    a=np.exp(1j*rng.uniform(-np.pi,np.pi,10000)).astype(np.complex64)
    q,codes,r=DensePhaseQuantizer.choose_precision(a)
    assert q.bits==8 and r['packed_bytes']==10000
    assert r['relative_error']<=.015 and r['cosine']>=.9999
    assert DensePhaseQuantizer.choose_precision(np.ones(100,dtype=np.complex64))[0].bits==1
    query=a*np.linspace(.1,2,len(a),dtype=np.float32)
    b=q.reconstruct(codes).astype(np.complex128)
    query=query.astype(np.complex128)
    exact=np.vdot(query,b).real/(np.linalg.norm(query)*np.linalg.norm(b))
    assert abs(q.score_prepared(codes,q.prepare_query(query))-exact)<1e-12
    with pytest.raises(ValueError):q.quantize(a*2)
    with pytest.raises(ValueError):q.prepare_query(np.zeros(q.dim))
    with pytest.raises(ValueError):DensePhaseQuantizer.choose_precision(a,max_relative_error=0.)



@pytest.mark.parametrize('bits',[4,6,8])
@pytest.mark.parametrize('count',[1,2,6])
def test_qfhrr_bundle_bound_includes_observed_complex_error(bits,count):
    from qfhrr_core import DensePhaseQuantizer
    codec=DensePhaseQuantizer(4096,bits)
    rng=np.random.default_rng(773)
    a=np.exp(1j*rng.uniform(-np.pi,np.pi,(count,codec.dim))).astype(np.complex64)
    codes,bound=codec.bundle_with_error_bound([codec.quantize(v) for v in a])
    exact=np.exp(1j*np.angle(np.sum(a,axis=0))).astype(np.complex64)
    observed=float(np.mean(np.abs(exact-codec.reconstruct(codes))))
    assert 0<=observed<=bound<=2.
    np.testing.assert_array_equal(codes,codec.bundle([codec.quantize(v) for v in a]))


def test_qfhrr_cancellation_has_worst_case_bound():
    from qfhrr_core import DensePhaseQuantizer
    q=DensePhaseQuantizer(64,8)
    a=np.zeros(q.dim,dtype=np.uint8)
    b=np.full(q.dim,128,dtype=np.uint8)
    codes,bound=q.bundle_with_error_bound([a,b])
    assert bound==2.
    assert np.all(codes==0)
