from contextlib import contextmanager
import numpy as np
import pytest
from wave_batch_probe import BatchProbe, normalized_batch, cpu_scores, gpu_admission, RESERVE_BYTES
from wave_associative_search import _cosine
from test_wave_associative_search import populate
from test_wave_source_memory import source


def batch():
    r=np.random.default_rng(32)
    q=np.exp(1j*r.uniform(-np.pi,np.pi,(2,256))).astype(np.complex64)
    a=np.exp(1j*r.uniform(-np.pi,np.pi,(8,2,256))).astype(np.complex64)
    ref=[[_cosine(x,y) for x,y in zip(q,v)] for v in a]
    return q,a,ref


def resources(**kwargs):
    sample=dict(observed_at=10.,free_bytes=2*RESERVE_BYTES,active_inferences=0,exclusive_lease=True)
    sample.update(kwargs)
    return sample,dict(state='NORMAL',sample_stale=False,unknown_metrics=[],budgets={'allow_new_loads':True})


def test_cpu_matches_scalar():
    q,a,ref=batch(); r=BatchProbe().compare(q,a,ref)
    assert r['cpu_max_delta']<1e-12 and not r['cpu_top_changed']
    assert r['gpu_status']=='NO_BACKEND_OR_LEASE'
    with pytest.raises(ValueError): normalized_batch(q,np.zeros_like(a))
    with pytest.raises(ValueError): normalized_batch(q,np.tile(a,(2,1,1)))


def test_gate_requires_fresh_and_exclusive_resources():
    s,d=resources(); assert gpu_admission(s,d,100,now=10.)=='ADMITTED_SHADOW'
    for kwargs in ({'observed_at':7.},{'exclusive_lease':False},{'free_bytes':None}):
        s,d=resources(**kwargs); assert gpu_admission(s,d,100,now=10.)=='UNVERIFIED_RESOURCES'
    s,d=resources(free_bytes=RESERVE_BYTES); assert gpu_admission(s,d,100,now=10.)=='VRAM_HEADROOM'
    s,d=resources(active_inferences=1); assert gpu_admission(s,d,100,now=10.)=='RESOURCE_PRESSURE'
    s,d=resources(); d['state']='HIGH_LOAD';assert gpu_admission(s,d,100,now=10.)=='RESOURCE_PRESSURE'


def test_shadow_backend_and_lease_release():
    q,a,ref=batch(); events=[]
    @contextmanager
    def lease():
        events.append('enter')
        try:yield resources()
        finally:events.append('exit')
    def simulated(q,a):return np.einsum('cd,ncd->nc',q,a)
    p=BatchProbe(accelerator=simulated,lease=lease,clock=lambda:10.)
    r=p.compare(q,a,ref)
    assert r['gpu_status']=='MATCHED_SHADOW' and r['gpu_max_delta']<1e-5
    assert events==['enter','exit'] and not r['production_result_changed']
    assert p.compare(q,a,ref)['gpu_status']=='THROTTLED'


def test_gpu_error_and_pressure_do_not_change_cpu():
    q,a,ref=batch(); calls=[]
    @contextmanager
    def busy():yield resources(active_inferences=1)
    def fail(*args): calls.append(1);raise RuntimeError('simulated')
    assert BatchProbe(accelerator=fail,lease=busy,clock=lambda:10.).compare(q,a,ref)['gpu_status']=='RESOURCE_PRESSURE'
    assert not calls
    @contextmanager
    def free():yield resources()
    r=BatchProbe(accelerator=fail,lease=free,clock=lambda:10.).compare(q,a,ref)
    assert r['gpu_status']=='UNAVAILABLE' and r['cpu_max_delta']<1e-12
    r=BatchProbe(accelerator=lambda q,a:np.ones(a.shape[:2]),lease=free,clock=lambda:10.).compare(q,a,ref)
    assert r['gpu_status']=='DIVERGED'


def test_search_probe_preserves_rankings(source):
    a,_,_=populate(source)
    original=a.search('chat',text='porta',roles={'object':'dobradiça'})
    r=a.search('chat',text='porta',roles={'object':'dobradiça'},batch_probe=BatchProbe())
    assert r['ranked']==original['ranked'] and r['baseline']==original['baseline']
    assert r['batch_probe']['rows']==3 and r['batch_probe']['cpu_max_delta']<1e-12
    class Broken:
        def compare(self,*args):raise RuntimeError('failure')
    r=a.search('chat',text='porta',batch_probe=Broken())
    assert r['status']=='CANDIDATES' and r['batch_probe']['status']=='UNAVAILABLE'
