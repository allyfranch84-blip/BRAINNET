"""Read-only effect investigation with deterministic clock; no native IO."""
from motor_sequence import reobserve_uncertain_effect


class Budget:
    def __init__(self):
        self.now = 10.0
        self.deadline_monotonic = 20.0
        self.cancellation_event = self
        self.cancelled = False

    def check_active(self):
        if self.cancelled or self.now >= self.deadline_monotonic:
            raise RuntimeError('inactive')

    def wait(self, seconds):
        self.now += seconds
        return self.cancelled

    def clock(self):
        return self.now


class Present:
    def __init__(self, budget, mode='fresh'):
        self.budget, self.mode, self.calls = budget, mode, 0

    def observation_receipt(self):
        self.calls += 1
        now = self.budget.now
        start = now - .01 if self.mode == 'fresh' and self.calls > 1 else 9.0
        if self.mode == 'cancel':
            self.budget.cancelled = True
        return {'schema': 'brainnet.perceptual_present.receipt.v1',
                'clock': 'monotonic_session', 'at': now,
                'channels': {'spatial': {'status': 'OBSERVED', 'started': start,
                             'ended': now, 'version': self.calls, 'private': 'secret'},
                             'uia': {'status': 'STALE', 'started': now,
                                     'ended': now, 'version': 9}}}


def invoke(outcome=None, mode='fresh'):
    budget = Budget()
    present = Present(budget, mode)
    result = reobserve_uncertain_effect(outcome or {'status': 'INPUT_SENT', 'dispatched': True},
                                        present, budget, clock=budget.clock)
    return result, present, budget


def test_fresh_after_attempt_and_no_authority():
    result, present, _ = invoke()
    assert result['status'] == 'FRESH_METADATA' and present.calls == 2
    assert set(result['channels']) == {'spatial'}
    assert result['channels']['spatial']['started'] >= 10
    assert 'secret' not in repr(result)
    assert not result['effect_verified'] and not result['goal_verified']
    assert not result['action_authorized'] and not result['replay_allowed']
    assert result['requires_replan']


def test_pre_attempt_samples_not_promoted_and_wait_bounded():
    result, present, budget = invoke(mode='old')
    assert result['status'] == 'NO_FRESH_METADATA'
    assert result['channels'] == {} and present.calls <= 16
    assert budget.now <= 10.750001


def test_partial_uses_last_receipt():
    result, present, _ = invoke({'status': 'PARTIAL', 'dispatched': True,
        'sequence_results': [{'status': 'EFFECT_VERIFIED', 'dispatched': True},
                             {'status': 'EFFECT_UNVERIFIED', 'dispatched': None}]})
    assert result['status'] == 'FRESH_METADATA' and present.calls == 2


def test_no_uncertain_dispatch_does_not_poll():
    for outcome in ({'status': 'EFFECT_VERIFIED', 'dispatched': True},
                    {'status': 'GOAL_UNVERIFIED', 'dispatched': False},
                    {'status': 'ACTION_BLOCKED', 'dispatched': False}):
        result, present, _ = invoke(outcome)
        assert result is None and present.calls == 0


def test_cancel_during_read_rejects_receipt():
    result, present, _ = invoke(mode='cancel')
    assert result['status'] == 'UNAVAILABLE' and result['channels'] == {}
    assert present.calls == 1


def test_missing_sensor_and_exhausted_budget():
    budget = Budget()
    outcome = {'status': 'INPUT_SENT', 'dispatched': True}
    assert reobserve_uncertain_effect(outcome, None, budget, clock=budget.clock)['status'] == 'UNAVAILABLE'
    present = Present(budget)
    budget.cancelled = True
    assert reobserve_uncertain_effect(outcome, present, budget, clock=budget.clock)['status'] == 'UNAVAILABLE'
    assert present.calls == 0


def test_malformed_receipt_is_not_evidence():
    budget = Budget()
    class Invalid:
        def observation_receipt(self):
            return {'clock': 'UTC', 'channels': {}}
    result = reobserve_uncertain_effect({'status': 'INPUT_SENT'}, Invalid(), budget, clock=budget.clock)
    assert result['status'] == 'UNAVAILABLE' and result['channels'] == {}



def test_actual_reobservation_receipt_is_shared_without_replay():
    from cognitive_reflection import ReflectionJournal,uncertain_effect_code
    from moac_focus import CognitiveFocus
    for mode,code in (('fresh','MOTOR_EFFECT_METADATA_ONLY'),('old','MOTOR_EFFECT_OBSERVATION_MISSING')):
        receipt,present,budget=invoke(mode=mode)
        outcome={'status':'INPUT_SENT','dispatched':True,'effect_investigation':receipt}
        assert uncertain_effect_code(outcome)==code
        row=ReflectionJournal().record(outcome,'motor-test')
        assert row['code']==code and row['status']=='GOAL_UNVERIFIED'
        f=CognitiveFocus()
        assert f.observe_task(outcome,{'task_id':'motor-test','inflight':0,'inference_calls_used':0})==['CATALOGED']
        assert f.snapshot()['by_kind']=={'FAILURE':1}
        assert not receipt['replay_allowed'] and not receipt['effect_verified']
        assert present.calls<=16
