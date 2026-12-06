from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import numpy as np
import pytest
from adapter import candidates, dense, compact_prepare, compact_search
from phase_codec import encode, decode


def fixture(seed=42):
    rng = np.random.default_rng(seed)
    matrix = np.exp(1j * rng.uniform(-np.pi, np.pi, (64, 10000))).astype(np.complex64)
    matrix[1] = matrix[0]
    mask = rng.random(64) < .2
    mask[0], mask[1] = True, False
    return matrix, matrix[0].copy(), mask


def test_fallback():
    m,q,e = fixture()
    with patch('adapter.importlib.import_module', side_effect=ImportError):
        ids,scores,backend = candidates(m,q,e,mode='native')
    assert backend == 'numpy_unavailable'
    np.testing.assert_array_equal(ids,[0])
    np.testing.assert_allclose(scores,[1.],atol=1e-6)


def test_layout_and_validation():
    m,q,e = fixture()
    assert candidates(m[:,::-1],q[::-1],e,mode='native')[2] == 'numpy_layout'
    with pytest.raises(ValueError): candidates(m,q.astype(np.complex128),e)
    with pytest.raises(ValueError): candidates(m,q,e[:-1])


def test_compact_parity():
    m,q,e = fixture()
    for mask in (e,np.ones_like(e),np.zeros_like(e)):
        a,b = dense(m,q,mask),compact_search(compact_prepare(m,mask),q)
        np.testing.assert_array_equal(a[0],b[0])
        np.testing.assert_allclose(a[1],b[1],rtol=1e-5,atol=1e-6)


def test_concurrent_read_only_numpy():
    m,q,e = fixture()
    for a in (m,q,e): a.flags.writeable = False
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: candidates(m,q,e),range(32)))
    for ids,scores,backend in results:
        np.testing.assert_array_equal(ids,[0])
        np.testing.assert_allclose(scores,[1.],atol=1e-6)
        assert backend == 'numpy'


def test_phase_codec():
    m,q,e = fixture()
    c=encode(m); decoded=decode(c)
    assert c.nbytes*4 == m.nbytes
    assert np.max(np.abs(decoded-m)) < 5e-5
    np.testing.assert_array_equal(dense(m,q,e)[0],dense(decoded,q,e)[0])
    with pytest.raises(ValueError): encode(m*.5)
    with pytest.raises(ValueError): encode(np.array([complex(float('nan'),0)],dtype=np.complex64))


def test_native_if_available():
    pytest.importorskip('brainnet_native_experiment')
    m,q,e = fixture()
    for mask in (e,np.ones_like(e),np.zeros_like(e)):
        ids,scores,backend=candidates(m,q,mask,mode='native')
        assert backend=='rust'
        expected=dense(m,q,mask)
        np.testing.assert_array_equal(ids,expected[0])
        np.testing.assert_allclose(scores,expected[1],rtol=1e-5,atol=1e-6)
    b=np.array([[.6999+0j]*10000,[.7001+0j]*10000],dtype=np.complex64)
    ids,_,backend=candidates(b,np.ones(10000,dtype=np.complex64),np.ones(2,dtype=bool),mode='native')
    assert backend=='numpy_uncertain'
    np.testing.assert_array_equal(ids,[1])
    for a in (m,q,e): a.flags.writeable=False
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _: candidates(m,q,e,mode='shadow'),range(32)))
    assert all(result[2]=='shadow_match' for result in results)


def test_phase_cutoff_counterexample():
    # Document a negative result: compact phases must not decide eligibility.
    q=np.ones(10000,dtype=np.complex64)
    thresholds=np.array([.69998,.69999,.699999,.7,.700001,.70001,.70002])
    m=np.exp(1j*np.arccos(thresholds[:,None])*np.ones((len(thresholds),10000))).astype(np.complex64)
    decoded=decode(encode(m)); e=np.ones(len(m),dtype=bool)
    # BLAS rounding is platform-dependent. Compare scalar mathematical scores
    # to show quantization itself moves the .69999 row across .70.
    assert float(m[1,0].real)<.70<float(decoded[1,0].real)
    assert np.max(np.abs(m-decoded))<5e-5
