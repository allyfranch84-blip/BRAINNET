import numpy as np
from active_wave_field import ActiveWaveField
from wave_shadow_recall import ShadowRecall


def test_context_decay_and_independent_copy():
    now = [10.]
    f = ActiveWaveField(clock=lambda: now[0])
    assert f.context_vector() is None
    assert f.ingest('generation', np.array([1,0]), sequence=1, captured_at=10.)
    np.testing.assert_allclose(f.context_vector(), [.2,0])
    c = f.context_vector()
    c[:] = 0
    now[0] += 2.
    np.testing.assert_allclose(f.context_vector(), [.1,0])
    now[0] += 11.
    assert f.context_vector() is None


def test_real_field_shadow_comparison_and_cancellation():
    now = [10.]
    f = ActiveWaveField(clock=lambda: now[0])
    s = ShadowRecall(clock=lambda: now[0])
    assert f.ingest('generation', np.array([0,1j]), sequence=1, captured_at=10.)
    c = s.capture(f, 2)
    s.compare([.80,.79], [np.array([1,0]),np.array([0,1j])], c)
    assert s.snapshot()['counts']['changed'] == 1
    assert f.ingest('binding', np.array([0,-1j]), sequence=2, captured_at=10.)
    np.testing.assert_allclose(f.context_vector(), [0,0])
    now[0] += .5
    assert s.capture(f, 2) is None
    assert s.snapshot()['counts']['no_context'] == 1
