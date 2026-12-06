from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pytest
from adapter import dense
from paged_probe import PagedRows, runs, span_search


def equal(a,b):
    np.testing.assert_array_equal(a[0],b[0])
    np.testing.assert_allclose(a[1],b[1],rtol=1e-5,atol=1e-6)


def test_runs():
    assert runs(np.array([0,1,1,0,1],dtype=bool)) == ((1,3),(4,5))
    assert runs(np.zeros(0,dtype=bool)) == ()


@pytest.mark.parametrize('fraction',[0,.05,.5,1])
def test_span_parity(fraction):
    rng=np.random.default_rng(31)
    m=np.exp(1j*rng.uniform(-np.pi,np.pi,(97,10000))).astype(np.complex64)
    m[10]=m[0]
    q=m[0].copy(); mask=rng.random(len(m))<fraction
    for start,stop in runs(mask):
        assert np.shares_memory(m[start:stop],m)
    equal(dense(m,q,mask),span_search(m,q,runs(mask)))


def test_page_allocation_and_mutation():
    store=PagedRows(130,10000,64)
    q=np.ones(10000,dtype=np.complex64); m=np.zeros((130,10000),dtype=np.complex64)
    mask=np.ones(130,dtype=bool)
    assert store.allocated_bytes==0
    for idx in [0,65,129]:
        store.put(idx,q); m[idx]=q
    equal(dense(m,q,mask),store.search(q,mask))
    assert store.allocated_bytes==m.nbytes+130
    store.remove(65); m[65]=0
    assert store.allocated_bytes==66*(80000+1)
    equal(dense(m,q,mask),store.search(q,mask))
    store.put(65,-q); m[65]=-q
    equal(dense(m,q,mask),store.search(q,mask))
    with pytest.raises(ValueError): store.put(130,q)


def test_concurrent_mutation():
    store=PagedRows(64,10000,8)
    q=np.ones(10000,dtype=np.complex64); mask=np.ones(64,dtype=bool)
    def writer():
        for _ in range(100):
            store.put(0,q); store.put(0,-q); store.remove(0)
    def reader():
        for _ in range(100):
            ids,scores=store.search(q,mask)
            assert ids.tolist() in ([],[0])
            if len(ids): np.testing.assert_allclose(scores,[1],atol=1e-6)
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures=[pool.submit(writer)]+[pool.submit(reader) for _ in range(4)]
        for future in futures: future.result()
    assert store.allocated_bytes==0
