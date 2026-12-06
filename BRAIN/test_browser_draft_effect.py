"""P0 write receipt regression; no model, network, or physical input."""
import threading
import time
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import pytest
from browser_task_plan import draft_readback_verified, resume
from browser_composer_goal import compose_in_functional_field
from execution_authority import authorization_scope


def valid_result():
    return {'status':'EFFECT_VERIFIED',
            'composition_receipt':{'insert_requested':True,'exact':True,
                                   'focused':True,'submit_requested':False}}


@pytest.mark.parametrize('key,value', [
    ('insert_requested',False), ('exact',False), ('focused',False),
    ('submit_requested',True), ('exact',1), ('submit_requested',0),
])
def test_reject_invalid_receipt_fields(key,value):
    r=valid_result()
    r['composition_receipt'][key]=value
    assert not draft_readback_verified(r)


@pytest.mark.parametrize('result',[None,{}, {'status':'EFFECT_VERIFIED'},
    {'status':'EFFECT_VERIFIED','composition_receipt':[]},
    {'status':'GOAL_UNVERIFIED','composition_receipt':valid_result()['composition_receipt']}])
def test_reject_status_only_or_malformed(result):
    assert not draft_readback_verified(result)


def test_accept_exact_readback():
    assert draft_readback_verified(valid_result())


@pytest.mark.parametrize('count',[0,2])
def test_focus_without_single_selection_is_not_write(count):
    def focus(*args,**kwargs):
        for _ in range(count):
            kwargs['on_verified']({'id':1})
        return {'status':'EFFECT_VERIFIED'}
    with patch('browser_composer_goal.focus_referenced_field',side_effect=focus), \
         patch('browser_composer_goal.write_text_to_focused_field') as write:
        r=compose_in_functional_field(Mock(),{}, {'label':None,'concept':'message_composer','text':'fixture'},budget=Mock())
    assert r['status']=='TARGET_REQUIRED'
    assert not draft_readback_verified(r)
    write.assert_not_called()


@pytest.mark.parametrize('adapter_result,expected,verified',[
    (valid_result(),'PLAN_COMPLETED',True),
    ({'status':'EFFECT_VERIFIED'},'PARTIAL',False),
])
def test_resume_distinguishes_readback_from_status(adapter_result,expected,verified):
    context={'kind':'NATIVE_TAB','status':'LOADED','tab_id':'a','url':'https://fixture.invalid/','generation':1}
    p={'steps':[{'op':'write','value':'fixture'}],
       'frames':[NS(operation='write',postconditions=('draft_readback_verified',))],
       'recipient':'','index':0,'chat':'fixture','expires':time.monotonic()+60,
       'phase':'PROPOSED','context':dict(context),'receipts':[]}
    bridge=NS(_active_workspace_chat='fixture',_browser_task_plan=p,
              _situated_web_request=Mock(return_value=adapter_result))
    budget=NS(check_active=Mock())
    with authorization_scope(threading.Event()):
        r=resume(bridge,context,budget)
        assert resume(bridge,context,budget)['status']=='TARGET_REQUIRED'
    assert r['status']==expected
    assert r['task_plan']['receipts'][0]['draft_readback_verified'] is verified
    assert r['task_plan']['receipts'][0]['effect_verified'] is verified
    assert r['goal_verified'] is False
    bridge._situated_web_request.assert_called_once()
