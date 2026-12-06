"""Mandatory actual native calls after build; no fake backend in parity tests."""
import os
import numpy as np
import pytest
from adapter import candidates, dense


@pytest.fixture(scope='module')
def native():
    if os.environ.get('BRAINNET_REQUIRE_NATIVE') == '1':
        import brainnet_native_experiment as module
    else:
        module = pytest.importorskip('brainnet_native_experiment')
    assert module.API_VERSION == 1
    return module


def equal(reference, actual):
    np.testing.assert_array_equal(reference[0], actual[0])
    np.testing.assert_allclose(reference[1], actual[1], rtol=1e-5, atol=1e-6)


@pytest.mark.parametrize('seed', [17, 91, 2026])
@pytest.mark.parametrize('dim', [32, 1000, 10000])
def test_native_candidates(native, seed, dim):
    rng = np.random.default_rng(seed)
    q = np.exp(1j * rng.uniform(-np.pi, np.pi, dim)).astype(np.complex64)
    matrix = np.stack([q, -q, q, q * np.complex64(.8), q * np.complex64(.6)])
    mask = np.array([True, True, False, True, True])
    ids, scores, backend = candidates(matrix, q, mask, mode='native')
    assert backend == 'rust'
    equal(dense(matrix, q, mask), (ids, scores))
    np.testing.assert_array_equal(ids, [0, 3])


@pytest.mark.parametrize('offset', [-.00001, 0., .00001])
def test_cutoff(native, offset):
    q = np.ones(10000, dtype=np.complex64)
    matrix = np.full((1, len(q)), .70 + offset, dtype=np.complex64)
    mask = np.ones(1, dtype=bool)
    actual = candidates(matrix, q, mask, mode='native')
    assert actual[2] == 'numpy_uncertain'
    equal(dense(matrix, q, mask), actual)


def test_no_eligible(native):
    q = np.ones(64, dtype=np.complex64)
    matrix = np.ones((3, len(q)), dtype=np.complex64)
    mask = np.zeros(3, dtype=bool)
    actual = candidates(matrix, q, mask, mode='native')
    assert actual[2] == 'rust'
    equal(dense(matrix, q, mask), actual)


def test_nonfinite_and_layout_fallback(native):
    q = np.ones(64, dtype=np.complex64)
    matrix = np.ones((3, len(q)), dtype=np.complex64)
    mask = np.ones(3, dtype=bool)
    matrix[0, 0] = np.nan
    actual = candidates(matrix, q, mask, mode='native')
    assert actual[2] == 'numpy_uncertain'
    equal(dense(matrix, q, mask), actual)
    matrix[0, 0] = 1
    matrix = np.asfortranarray(matrix)
    actual = candidates(matrix, q, mask, mode='native')
    assert actual[2] == 'numpy_layout'
    equal(dense(matrix, q, mask), actual)
