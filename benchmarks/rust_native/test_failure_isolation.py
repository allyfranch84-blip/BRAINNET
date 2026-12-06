from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pytest
import adapter


@pytest.fixture
def inputs():
    q = np.ones(16, dtype=np.complex64)
    m = np.stack([q, q, -q, q])
    e = np.array([True, False, True, True])
    return m, q, e


def run_fake(inputs, result=None, exc=None, mode='shadow'):
    def search(*args):
        if exc is not None:
            raise exc
        return result
    native = SimpleNamespace(API_VERSION=1, masked_candidates=search)
    with patch.object(adapter.importlib, 'import_module', return_value=native):
        return adapter.candidates(*inputs, mode=mode)


def reference(inputs, result, reason):
    ids, scores = adapter.dense(*inputs)
    np.testing.assert_array_equal(result[0], ids)
    np.testing.assert_array_equal(result[1], scores)
    assert result[2] == reason


@pytest.mark.parametrize('mode', ['shadow', 'native'])
def test_ordinary_failure(inputs, mode):
    reference(inputs, run_fake(inputs, exc=RuntimeError('fixture'), mode=mode), 'numpy_native_error')


@pytest.mark.parametrize('result', [
    ([1], [1.], False), ([0, 0], [1., 1.], False),
    ([3, 0], [1., 1.], False), ([4], [1.], False),
    ([-1], [1.], False), ([0.5], [1.], False),
    ([0], [], False), ([0], [float('nan')], False),
    ([0], [0.6], False), ([0], [1.], 'false'),
    ([[0]], [1.], False), ([0], ['1.0'], False),
])
def test_bad_receipt(inputs, result):
    reference(inputs, run_fake(inputs, result, mode='native'), 'numpy_invalid_receipt')


@pytest.mark.parametrize('exc', [KeyboardInterrupt(), SystemExit(), MemoryError()])
def test_abort_not_swallowed(inputs, exc):
    with pytest.raises(type(exc)):
        run_fake(inputs, exc=exc)


def test_bad_import(inputs):
    with patch.object(adapter.importlib, 'import_module', side_effect=RuntimeError('fixture')):
        reference(inputs, adapter.candidates(*inputs, mode='native'), 'numpy_import_error')


def test_good_shadow_and_mismatch(inputs):
    reference(inputs, run_fake(inputs, ([0, 3], [1., 1.], False)), 'shadow_match')
    reference(inputs, run_fake(inputs, ([0], [1.], False)), 'shadow_mismatch')
    reference(inputs, run_fake(inputs, ([], [], False)), 'shadow_mismatch')


def test_uncertainty(inputs):
    reference(inputs, run_fake(inputs, ([], [], True)), 'numpy_uncertain')


def test_reference_failure_not_hidden(inputs):
    with patch.object(adapter, 'dense', side_effect=RuntimeError('reference')):
        with pytest.raises(RuntimeError, match='reference'):
            run_fake(inputs, ([0], [0.6], False))
