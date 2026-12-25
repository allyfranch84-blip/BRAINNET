"""Actual DeskForge context and request contracts; no model, pixels or native input."""
import ast
import logging
from pathlib import Path
import threading
import time
from unittest.mock import Mock

import pytest
from PIL import Image
from adaptive_resource_controller import SharedTaskBudget, ExecutionLimits, BudgetExhausted
import desktop_visual_grounding as visual

WINDOW={'hwnd':101,'pid':22,'started':1000.0,'app':'Private.exe','rect':(0,0,100,100)}
PLAN={'status':'execute','steps':[{'action':'open_app','target':'secret application title'}]}
MOVE={'status':'execute','steps':[{'action':'move_to','target':'secret field name'}]}
LOCATE={'action':'locate_control','target_role':'button','target':'Open settings'}
OPEN={'status':'EFFECT_VERIFIED','code':'APP_WINDOW_VERIFIED','dispatched':True,'context_window':WINDOW,
      'reply':'secret application was opened'}
MOVED={'status':'EFFECT_VERIFIED','code':'TARGET_HIT_VERIFIED','dispatched':True,'context_window':WINDOW,
       'motor_results':[{'status':'EFFECT_VERIFIED','code':'TARGET_HIT_VERIFIED','dispatched':True,
                         'target':(321,456),'name':'secret field name'}]}
ACTUAL='A:/Modelos/DeskForge/model.gguf'


def budget():
    return SharedTaskBudget('task','FAST',time.monotonic()+90,threading.Event(),
                            ExecutionLimits(8,8,3,1600))

def transport(*,busy=False,cache=0):
    return Mock(side_effect=[{'data':[{'id':ACTUAL}]},[{'is_processing':busy}],
        {'choices':[{'finish_reason':'stop','message':{'content':'pyautogui.click(0.5000, 0.5000)'}}],
         'usage':{'prompt_tokens':1024,'completion_tokens':12},'timings':{'cache_n':cache}}])

def test_same_current_window_and_same_budget_only():
    b=budget()
    assert b.record_verified_desktop_step(PLAN,OPEN)
    assert b.record_verified_desktop_step(MOVE,MOVED)
    assert visual.deskforge_context_steps(b,WINDOW)==('APP_OPEN_VERIFIED','CURSOR_TARGET_VERIFIED')
    for other in (None,{**WINDOW,'hwnd':102},{**WINDOW,'pid':23},{**WINDOW,'started':1001.0},
                  {k:v for k,v in WINDOW.items() if k!='started'}):
        assert visual.deskforge_context_steps(b,other)==()
    assert visual.deskforge_context_steps(budget(),WINDOW)==()
    # Even if a plan has history or a forged step field, only the explicit
    # verified-step parameter enters the template.
    result=visual.deskforge_task({**LOCATE,'history':['secret'], 'verified_steps':['APP_OPEN_VERIFIED']})
    assert 'No verified prior action' in result and 'Opened the current' not in result
    result=visual.deskforge_task(LOCATE,steps=visual.deskforge_context_steps(b,WINDOW))
    assert 'Opened the current application (verified).' in result
    assert 'Moved cursor to a target (position verified).' in result
    assert all(secret not in result for secret in ('secret','Private.exe','321','456','1000.0','HWND','task_id'))

@pytest.mark.parametrize('receipt',[{'status':'INPUT_SENT'}, {'status':'GOAL_UNVERIFIED'},
    {'dispatched':False},{'dispatched':None},{'code':'APP_WINDOW_UNCONFIRMED'},
    {'context_window':{'hwnd':1,'pid':2}}, {'effect_verified':False},
    {'effect_investigation':{}},{'sequence_results':[]}])
def test_no_unverified_simulated_or_input_only_steps(receipt):
    b=budget()
    assert not b.record_verified_desktop_step(PLAN,{**OPEN,**receipt})
    assert visual.deskforge_context_steps(b,WINDOW)==()


def test_policy_bounds_history_and_replaces_other_window():
    b=budget()
    b.record_verified_desktop_step(PLAN,OPEN)
    for _ in range(5):assert b.record_verified_desktop_step(MOVE,MOVED)
    assert visual.deskforge_context_steps(b,WINDOW)==('CURSOR_TARGET_VERIFIED',)*3
    assert b.record_verified_desktop_step(PLAN,{**OPEN,'context_window':{**WINDOW,'hwnd':99}})
    assert visual.deskforge_context_steps(b,WINDOW)==()
    assert visual.deskforge_context_steps(b,{**WINDOW,'hwnd':99})==('APP_OPEN_VERIFIED',)
    assert 'verified_desktop_steps' not in b.snapshot()
    b.cancellation_event.set()
    assert not b.record_verified_desktop_step(PLAN,OPEN)
    with pytest.raises(BudgetExhausted):visual.deskforge_context_steps(b,WINDOW)


def test_actual_bridge_receipt_producer_and_location_context_consumer(monkeypatch):
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(node for node in ast.walk(tree) if isinstance(node,ast.FunctionDef) and node.name=='_run_remembered_plan')
    ns={'logger':logging.getLogger('fixture')}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'BRAINNET.py','exec'),ns)
    bridge=Mock()
    bridge._execute_motor_plan.return_value=OPEN
    b=budget()
    result=ns[method.name](bridge,PLAN,b,None,None,None,None,'FIXTURE','fixture',key=None)
    assert result is OPEN
    assert b.verified_desktop_steps(WINDOW)==('APP_OPEN_VERIFIED',)
    t=transport(cache=0);monkeypatch.setattr(visual,'_deskforge_http',t)
    report=Mock()
    def capture(rect):return Image.new('RGB',(rect[2]-rect[0],rect[3]-rect[1]),'white')
    result=visual.locate_deskforge(WINDOW,{'m':{'rect':WINDOW['rect']}},LOCATE,b,capture=capture,
                owner=lambda *_:True,valid=lambda _:True,memory_check=lambda:5*1024**3,report=report)
    assert result['status']=='VISUAL_CANDIDATE' and not result['semantic_verified']
    assert result['actual_model']==ACTUAL and result['verified_context_steps']==1
    assert result['cache_prompt_requested'] is False and result['cache_tokens_reported']==0
    post=t.call_args_list[-1].args[2]
    assert post['cache_prompt'] is False and len(post['messages'])==2
    assert 'Opened the current application (verified).' in post['messages'][1]['content'][1]['text']
    assert 'secret' not in post['messages'][1]['content'][1]['text']
    states=[call.args[0] for call in report.call_args_list]
    assert states[:3]==['PROCESSING','INFERENCE_RUNNING','INFERENCE_FINISHED']
    assert b.snapshot()['inference_calls_used']==1 and b.snapshot()['selected_model']==ACTUAL


def test_busy_preflight_does_not_record_inference_or_emit_running(monkeypatch):
    t=transport(busy=True);monkeypatch.setattr(visual,'_deskforge_http',t)
    report=Mock();b=budget()
    def capture(rect):return Image.new('RGB',(rect[2]-rect[0],rect[3]-rect[1]),'white')
    result=visual.locate_deskforge(WINDOW,{'m':{'rect':WINDOW['rect']}},LOCATE,b,capture=capture,
                owner=lambda *_:True,valid=lambda _:True,memory_check=lambda:5*1024**3,report=report)
    assert result['status']=='VISUAL_BUSY'
    assert b.snapshot()['inference_calls_used']==0
    assert all(c.args[0]!='INFERENCE_RUNNING' for c in report.call_args_list)
    assert t.call_count==2


def test_shared_request_on_dispatch_and_real_cache_receipt():
    t=transport(cache=17)
    dispatch=Mock()
    raw,usage=visual.deskforge_request(Image.new('RGB',(10,10)),'Describe current view',10,
        system='Only visible text.',max_tokens=128,response_format={'type':'json_object'},
        transport=t,on_dispatch=dispatch,check_active=budget().check_active)
    dispatch.assert_called_once_with(ACTUAL)
    assert usage['deskforge_cache_tokens_reported']==17 # request preference does not prove compliance
    post=t.call_args_list[-1].args[2]
    assert post['cache_prompt'] is False and post['response_format']=={'type':'json_object'}
    assert post['max_tokens']==128


def test_cancel_before_post_does_not_dispatch():
    b=budget();dispatch=Mock()
    def fake(method,path,payload,timeout):
        if path=='/v1/models':return {'data':[{'id':ACTUAL}]}
        if path=='/slots':
            b.cancellation_event.set()
            return [{'is_processing':False}]
        raise AssertionError('Canceled before POST')
    t=Mock(side_effect=fake)
    with pytest.raises(BudgetExhausted):
        visual.deskforge_request(Image.new('RGB',(10,10)),'Current scene',10,
                    transport=t,on_dispatch=dispatch,check_active=b.check_active)
    dispatch.assert_not_called()
    assert t.call_count==2
