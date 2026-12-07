import json
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from wave_scope import ScopedWaveField, indexed_task, task_scope, wave_origin, attributed, producer_scope


def put(field, task, producer, vector, operation='binding'):
    token = task_scope.set(task)
    try:
        with wave_origin(producer):
            return field.observe(operation, np.array(vector))
    finally:
        task_scope.reset(token)


def test_task_isolation_and_decay():
    now = [10.]
    f = ScopedWaveField(clock=lambda:now[0])
    assert put(f, 'private-a', 'hmem', [1,0])
    assert put(f, 'private-b', 'vision', [0,1])
    np.testing.assert_allclose(f.context_vector(task_id='private-a'), [.04,0])
    np.testing.assert_allclose(f.context_vector(task_id='private-b'), [0,.04])
    assert f.context_vector(task_id='absent') is None
    with indexed_task('private-a'):
        assert f.context_vector(task_id='private-b') is None
    now[0] += 2
    np.testing.assert_allclose(f.context_vector(task_id='private-a'), [.02,0])
    assert 'private-' not in json.dumps(f.snapshot())
    now[0] += 11
    assert f.context_vector(task_id='private-a') is None
    assert f.snapshot()['status'] == 'EMPTY'


def test_known_producers_only_and_nested_reset():
    f = ScopedWaveField()
    assert not put(f, None, 'vision', [1,0])
    assert not put(f, 'a', 'unknown', [1,0])
    @attributed('vision')
    def inner():
        assert producer_scope.get() == 'vision'
        raise ValueError('original')
    with indexed_task('a'):
        try:
            inner()
        except ValueError:
            pass
        assert producer_scope.get() == 'situation'
        with indexed_task('b'):
            assert task_scope.get() is None
        assert task_scope.get() == 'a'
    assert task_scope.get() is None and producer_scope.get() == 'unknown'


def test_capacity_and_per_producer_throttle():
    f = ScopedWaveField(clock=lambda:10.,max_fields=2)
    assert put(f, 'a', 'vision', [1,0])
    assert not put(f, 'a', 'vision', [0,1])
    assert put(f, 'a', 'hmem', [1,0])
    assert put(f, 'b', 'vision', [0,1])
    s = f.snapshot()
    assert s['retained_fields'] == 2 and s['evicted_fields'] == 1
    np.testing.assert_allclose(f.context_vector(task_id='a'), [.04,0])
    assert s['producers']['vision']['operations'] == 1


def test_threads_do_not_inherit_task_scope():
    f = ScopedWaveField()
    with indexed_task('main'):
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(task_scope.get).result() is None
            assert pool.submit(put,f,'worker','vision',[0,1]).result()
        assert task_scope.get() == 'main'
        assert f.context_vector(task_id='worker') is None
    np.testing.assert_allclose(f.context_vector(task_id='worker'), [0,.04],rtol=.01)


def test_monitor_global_throttle_does_not_hide_second_task():
    from waves import WaveMonitor
    m = WaveMonitor(clock=lambda:10.)
    with indexed_task('a'):
        a=np.array([1,0])
        assert m.observe('binding',a) is a
    with indexed_task('b'):
        b=np.array([0,1])
        assert m.observe('binding',b) is b
    np.testing.assert_allclose(m.scoped.context_vector(task_id='a'), [.04,0])
    np.testing.assert_allclose(m.scoped.context_vector(task_id='b'), [0,.04])
    assert m.snapshot()['channels'][0]['producer']=='situation'
    assert m.snapshot()['scoped']['retained_fields']==2
