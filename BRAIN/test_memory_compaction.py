"""Actual FHRR cache: exact reconstruction, bounds, concurrency and worker."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from threading import RLock,Event
from time import perf_counter
import hashlib
import json
from statistics import median
import numpy as np
import pytest
from hyperdimensional import FHRRHyperdimensionalEngine
from memory_maintenance_worker import Maintenance,Deferred
from test_memory_maintenance import seed,originals

def test_reclaim_exact_and_bounded():
    engine=FHRRHyperdimensionalEngine(dimension=10000)
    text='memória conceitual adaptativa'
    original=engine.text_to_hypervector(text).tobytes()
    for i in range(80):
        engine.text_to_hypervector('conceito'+str(i))
    before=sum(v.nbytes for v in engine._token_cache.values())
    r=engine.maintain_token_cache(target_bytes=0,max_evict=4,probe=True)
    assert r['evicted']==4 and r['released_payload_bytes']==4*80000
    assert r['before_payload_bytes']==before and not r['target_reached']
    assert r['codec_comparison']['codec']=='raw'
    assert r['codec_comparison']['candidate_payload_bytes']==r['codec_comparison']['original_payload_bytes']
    assert r['codec_comparison']['heldout_top_changed'] is False
    assert not r['codec_comparison']['applied']
    while not engine.maintain_token_cache(target_bytes=0,max_evict=256)['target_reached']:
        pass
    assert not engine._token_cache
    assert engine.text_to_hypervector(text).tobytes()==original
    assert engine.text_to_hypervector(text).tobytes()==FHRRHyperdimensionalEngine(dimension=10000).text_to_hypervector(text).tobytes()
    assert all(not v.flags.writeable for v in engine._token_cache.values())
    assert 'memória' not in json.dumps(r)
    json.dumps(r,allow_nan=False)

def test_cancel_before_eviction_and_concurrent_encoder():
    engine=FHRRHyperdimensionalEngine(dimension=256)
    texts=['memória e percepção','lápis e pincel','planejamento adaptativo']
    expected=[engine.text_to_hypervector(t).tobytes() for t in texts]
    def cancel():raise Deferred('PAUSED')
    with pytest.raises(Deferred):engine.maintain_token_cache(target_bytes=0,check=cancel)
    assert engine._token_cache
    def encode():
        for _ in range(10):
            assert [engine.text_to_hypervector(t).tobytes() for t in texts]==expected
    def trim():
        for _ in range(20):
            engine.maintain_token_cache(target_bytes=0,max_evict=4)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(encode),pool.submit(trim),pool.submit(encode)]
        for j in jobs:j.result(timeout=20)

def test_worker_real_motor_and_preserved_public_source(tmp_path):
    path=tmp_path/'hmem.db';index=seed(path);before=originals(index)
    engine=FHRRHyperdimensionalEngine(dimension=10000)
    # Actual encoder path generates >32 MiB of regenerable cache without
    # forming one huge bundle. Unique short labels use deterministic seed.
    for i in range(440):
        engine.text_to_hypervector('x'+str(i))
    assert sum(v.nbytes for v in engine._token_cache.values())>32*1024**2
    host=SimpleNamespace(is_running=True,_runtime_task_lock=RLock(),_runtime_tasks={},vsa=engine)
    w=Maintenance(host,path,lambda:{},resource=lambda:True)
    w.cycle()
    r=w.status()
    assert r['counts']['cache_evicted']>0
    assert r['counts']['cache_released_bytes']==r['token_cache']['released_payload_bytes']
    assert r['token_cache']['after_payload_bytes']<r['token_cache']['before_payload_bytes']
    assert originals(index)==before
    w.pause()
    with pytest.raises(Deferred,match='PAUSED'):w.cycle()

def test_cache_benchmark_controlled():
    # Same inputs, actual motor, identical outputs; no model calls.
    # Compare an already warm cache with clearing its reproducible entries.
    # Timing includes encoding and the maintenance operation, not full chat.
    texts=['memória relacional','controle de objetivos','pincel e grafite',
           'percepção de eventos','associação conceitual','evidência verificável']
    engine=FHRRHyperdimensionalEngine(dimension=10000)
    expected=[engine.text_to_hypervector(t).tobytes() for t in texts]
    before=sum(v.nbytes for v in engine._token_cache.values())
    samples={'warm':[],'reclaim_then_encode':[]};freed=[]
    for i in range(12):
        for mode in (('warm','reclaim_then_encode') if i%2==0 else ('reclaim_then_encode','warm')):
            start=perf_counter()
            if mode!='warm':
                row=engine.maintain_token_cache(target_bytes=0,max_evict=256)
                freed.append(row['released_payload_bytes'])
                assert row['target_reached']
            actual=[engine.text_to_hypervector(t).tobytes() for t in texts]
            samples[mode].append((perf_counter()-start)*1000)
            assert actual==expected
    print('R3_CACHE_BENCH '+json.dumps(dict(repetitions=12,dimensions=10000,
           exact_outputs=True,warm_payload_bytes=before,released_payload_bytes=min(freed),
           timing_ms={k:dict(p50=median(v),p95=sorted(v)[-1]) for k,v in samples.items()},
           process_rss_measured=False,chat_quality_measured=False),sort_keys=True))
