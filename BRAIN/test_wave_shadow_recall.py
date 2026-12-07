import json
import numpy as np
from wave_shadow_recall import ShadowRecall


class Active:
    def __init__(self, value):
        self.value = value
    def context_vector(self):
        return self.value


def test_shadow_can_disagree_without_mutating_candidates():
    s = ShadowRecall()
    rows = [np.array([1, 0]), np.array([0, 1])]
    original = [v.copy() for v in rows]
    c = s.capture(Active(np.array([0, 1])), 2)
    scores = [.8, .7]
    s.compare(scores, rows, c)
    result = s.snapshot()
    assert result['counts']['changed'] == 1
    assert result['latest']['baseline_top_rank_in_shadow'] == 2
    assert scores == [.8, .7]
    assert all(np.array_equal(a,b) for a,b in zip(rows,original))
    assert not result['production_result_changed'] and not result['ground_truth_available']
    json.dumps(result, allow_nan=False)


def test_stable_tie_and_snapshot_isolation():
    s = ShadowRecall()
    s.compare([.5,.5], [np.ones(2),np.ones(2)], np.array([.1,0]))
    a = s.snapshot()
    assert a['counts']['evaluated'] == 1 and a['counts']['changed'] == 0
    a['counts']['evaluated'] = -1
    a['latest']['candidates'] = 99
    assert s.snapshot()['counts']['evaluated'] == 1
    assert s.snapshot()['latest']['candidates'] == 2


def test_capture_limits_and_throttling():
    now=[10.]
    s=ShadowRecall(clock=lambda:now[0])
    a=Active(np.array([1,0]))
    assert s.capture(a,1) is None
    assert s.capture(a,65) is None
    assert s.capture(a,2) is not None
    assert s.capture(a,2) is None
    now[0]+=.3
    assert s.capture(Active(None),2) is None
    assert s.snapshot()['counts']==dict(evaluated=0,changed=0,no_context=1,insufficient=1,oversized=1,invalid=0,throttled=1)


def test_invalid_comparison_does_not_evaluate():
    s=ShadowRecall()
    s.compare([.8,.7], [np.ones(2),np.zeros(2)], np.array([1,0]))
    s.compare([.8,.7], [np.ones(2),np.ones(2)], np.array([2,0]))
    s.compare([.7,.8], [np.ones(2),np.ones(2)], np.array([1,0]))
    assert s.snapshot()['counts']['invalid']==3
    assert s.snapshot()['latest'] is None
