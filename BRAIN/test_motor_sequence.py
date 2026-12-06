"""Pure sequence tests: no desktop input, LLM, or Windows dependencies."""
from motor_intent import parse_response
from motor_sequence import execute_sequence, groups, goal_frames


def plan():
    return parse_response('{"status":"execute","steps":[{"action":"open_app","target":"paint"},{"action":"move_to","target":"Ampliar"},{"action":"click_target","target":"Ampliar","button":"left","count":1},{"action":"move","direction":"down","distance":100}]}')


def test_sequence_order_and_input_effect_distinction():
    seen=[]
    def run(group, receipts):
        seen.append(group[0]['action'])
        assert len(receipts)==len(seen)-1
        return {'status':'INPUT_SENT' if group[0]['action']=='click_target' else 'EFFECT_VERIFIED','reply':'ok','dispatched':True}
    result=execute_sequence(plan(),run,check_active=lambda:None)
    assert seen==['open_app','move_to','click_target']
    assert result['completed_steps']==2 and result['total_steps']==4
    assert result['input_only_steps']==1
    assert result['status']=='PARTIAL'
    assert result['sequence_results'][-1]['postconditions_verified'] is False


def test_failure_stops_remaining_steps():
    seen=[]
    def run(group, receipts):
        seen.append(group[0]['action'])
        return {'status':'EFFECT_VERIFIED' if len(seen)==1 else 'ACTION_BLOCKED','reply':'result','dispatched':len(seen)==1}
    result=execute_sequence(plan(),run,check_active=lambda:None)
    assert seen==['open_app','move_to']
    assert result['status']=='PARTIAL' and result['completed_steps']==1


def test_cancellation_prevents_dispatch():
    def cancel():
        raise RuntimeError('cancelled')
    def run(*args):
        raise AssertionError('must not dispatch')
    result=execute_sequence(plan(),run,check_active=cancel)
    assert result['status']=='CANCEL_REQUESTED'
    assert result['completed_steps']==0 and result['dispatched'] is False


def test_consecutive_moves_preflight_together_and_click_is_separate():
    value=parse_response('{"status":"execute","steps":[{"action":"move","direction":"up","distance":300},{"action":"click","button":"left","count":1},{"action":"move","direction":"down","distance":100}]}')
    assert [len(g) for g in groups(value['steps'])]==[2,1,1]


def test_frames_preserve_typed_operation_and_postcondition():
    frames=goal_frames(plan())
    assert [f.operation for f in frames]==['open_app','move_to','click_target','move']
    assert all(f.resource_kind=='desktop' and f.postconditions==('effect_verified',) for f in frames)
    assert frames[2].arguments()=={'button':'left','count':'1','target':'Ampliar'}


def test_final_input_is_not_completed_or_retried():
    value=parse_response('{"status":"execute","steps":[{"action":"click","button":"left","count":1}]}')
    calls=[]
    def run(group, receipts):
        calls.append(group)
        return {'status':'INPUT_SENT','reply':'sent','dispatched':True}
    result=execute_sequence(value,run,check_active=lambda:None)
    assert len(calls)==1
    assert result['status']=='INPUT_SENT'
    assert result['completed_steps']==0 and result['input_only_steps']==1
    assert result['dispatched'] is True


def test_read_only_postcondition_is_distinct():
    value=parse_response('{"status":"execute","steps":[{"action":"inspect_monitor","monitor":2}]}')
    assert goal_frames(value)[0].postconditions==('observation_received',)
    good=execute_sequence(value,lambda *args:{'status':'OBSERVED','dispatched':False},check_active=lambda:None)
    bad=execute_sequence(value,lambda *args:{'status':'EFFECT_VERIFIED','dispatched':False},check_active=lambda:None)
    assert good['status']=='OBSERVED' and good['completed_steps']==1
    assert bad['status']=='EFFECT_UNVERIFIED' and bad['completed_steps']==0


def test_verified_sequence_completes():
    result=execute_sequence(plan(),lambda *args:{'status':'EFFECT_VERIFIED','dispatched':True},check_active=lambda:None)
    assert result['status']=='EFFECT_VERIFIED'
    assert result['completed_steps']==result['total_steps']==4
    assert result['input_only_steps']==0
    assert all(r['postconditions_verified'] for r in result['sequence_results'])


def test_malformed_receipt_never_replays_or_advances():
    calls=[]
    def run(group, receipts):
        calls.append(group)
        return None
    result=execute_sequence(plan(),run,check_active=lambda:None)
    assert len(calls)==1 and result['completed_steps']==0
    assert result['status']=='EFFECT_UNVERIFIED' and result['dispatched'] is None
