"""Transport + journal + production motor method, with no real network or OS input."""
import ast
import io
import json
import logging
import os
from pathlib import Path
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.error import HTTPError

import pytest
import inference_backend as inference
import experience_journal
import capability_lab
from adaptive_resource_controller import SharedTaskBudget, ExecutionLimits, current_task_budget
from intent_grounding import public_teacher_app


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv('BRAINNET_FREE_TEACHER','1')
    monkeypatch.setenv('OPENROUTER_API_KEY','fixture-secret')


def budget():
    return SharedTaskBudget('fixture','FAST',time.monotonic()+60,threading.Event(),
                            ExecutionLimits(8,8,3,1600))


def response(model, target='chrome', *, cost=0, finish='stop', kind='atomic'):
    content={'intent_type':kind}
    if kind=='atomic':
        content['step']={'action':'open_app','target':target}
    return io.BytesIO(json.dumps({'model':model,'usage':{'cost':cost,'prompt_tokens':50,'completion_tokens':20},
        'choices':[{'finish_reason':finish,'message':{'content':json.dumps(content)}}]}).encode())


@pytest.mark.parametrize('text', ['não abra o Chrome','Como abrir o Chrome?', 'abra Chrome e Firefox',
    'abra Chrome com meu documento pessoal','abra meu programa secreto','abra Chrome; depois clique',
    'abra o Paint ou o Firefox','clique no Chrome','abra https://example.com'])
def test_private_ambiguous_and_non_atomic_never_leave_device(enabled,text):
    opener=Mock(side_effect=AssertionError('no network'))
    assert public_teacher_app(text) is None
    assert inference.free_motor_teacher(text,budget(),opener=opener) is None
    opener.assert_not_called()


def test_explicit_zero_price_bounded_second_model(enabled):
    first,second=inference.FREE_MOTOR_MODELS
    transport=Mock(side_effect=[response(first,'firefox'),response(second)])
    b=budget()
    assert inference.free_motor_teacher('Abra o Chrome',b,opener=transport)=={
        'status':'execute','steps':[{'action':'open_app','target':'chrome'}]}
    assert b.inference_calls_used==2
    for model,call in zip((first,second),transport.call_args_list):
        req=call.args[0]
        data=json.loads(req.data)
        assert req.full_url=='https://openrouter.ai/api/v1/chat/completions'
        assert data['model']==model and data['model'].endswith(':free')
        assert data['provider']['max_price']=={'prompt':0,'completion':0,'request':0}
        assert data['provider']['allow_fallbacks'] is False
        assert data['messages'][1]['content']=='Abra o aplicativo público chrome.'
        assert 'fixture-secret' not in req.data.decode()
        assert 0<call.kwargs['timeout']<=12


def test_disabled_or_quota_never_uses_paid_fallback(monkeypatch,enabled):
    transport=Mock(side_effect=HTTPError('https://openrouter.ai',429,'quota',{},None))
    assert inference.free_motor_teacher('Abra Chrome',budget(),opener=transport) is None
    assert transport.call_count==1
    monkeypatch.delenv('BRAINNET_FREE_TEACHER')
    assert inference.free_motor_teacher('Abra Chrome',budget(),opener=transport) is None
    assert transport.call_count==1


def test_positive_cost_and_cancel_never_return_plan(enabled):
    first=inference.FREE_MOTOR_MODELS[0]
    transport=Mock(return_value=response(first,cost=.01))
    assert inference.free_motor_teacher('Abra Chrome',budget(),opener=transport) is None
    assert transport.call_count==1
    b=budget()
    def cancel(*a,**k):
        b.cancellation_event.set()
        return response(first)
    with pytest.raises(Exception):
        inference.free_motor_teacher('Abra Chrome',b,opener=cancel)


def make_bridge(monkeypatch,tmp_path,local_reply,remote_reply,motor_receipt):
    # Compile the exact production methods so Linux doesn't need the Windows
    # GUI bootstrap. The model transport and actuator are fixture substitutes.
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf8'))
    cls=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='BrainnetBridge')
    names={'_execute_semantic_motor','_run_remembered_plan'}
    methods=[x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name in names]
    assert len(methods)==2
    namespace={'__file__':str(Path(__file__).with_name('BRAINNET.py')),'os':os,'time':time,'json':json,'logger':logging.getLogger('tester'),
        'current_authorization':lambda:current_task_budget.get().cancellation_event,
        'OLLAMA_GENERATE_URL':'http://127.0.0.1:11435/api/generate',
        'publish_temporal':Mock()}
    exec(compile(ast.Module(body=methods,type_ignores=[]),'BRAINNET.py','exec'),namespace)
    bridge=type('FixtureBridge',(),{name:namespace[name] for name in names})()
    bridge._kernel=SimpleNamespace()
    bridge._p4_lock=threading.Lock()
    bridge._ui_motor_window=None
    bridge._motor_plan_cache={}
    bridge._cognitive_context=Mock()
    bridge._cognitive_context.planner_context.return_value=({},None)
    bridge._execute_motor_plan=Mock(return_value=motor_receipt.copy())
    monkeypatch.setattr(capability_lab,'observe_physical_monitor',lambda:{'status':'OBSERVED'})
    local=Mock(return_value=inference.InferenceResult('fixture','local',local_reply,'ollama',5,25,'stop'))
    monkeypatch.setattr(inference,'HTTPInferenceBackend',lambda *a:SimpleNamespace(chat=local))
    journal_class=experience_journal.ExperienceJournal
    monkeypatch.setattr(experience_journal,'ExperienceJournal',lambda _:journal_class(tmp_path))
    transport=Mock(side_effect=remote_reply)
    monkeypatch.setattr(inference,'local_http_opener',lambda:transport)
    return bridge,local,transport


def execute(bridge,text):
    b=budget()
    token=current_task_budget.set(b)
    try:
        return bridge._execute_semantic_motor(text)
    finally:
        current_task_budget.reset(token)


VERIFIED={'status':'EFFECT_VERIFIED','dispatched':True,'reply':'fixture window verified',
          'context_window':{'app':'chrome.exe','hwnd':21,'pid':42,'started':100.0}}
UNSUPPORTED='{"intent_type":"unsupported"}'


def test_real_motor_method_success_teaches_then_reuses_after_reopen(enabled,monkeypatch,tmp_path):
    model=inference.FREE_MOTOR_MODELS[0]
    bridge,local,remote=make_bridge(monkeypatch,tmp_path,UNSUPPORTED,[response(model)],VERIFIED)
    result=execute(bridge,'Abra Chrome')
    assert result['motor_source']=='FREE_TEACHER' and result.get('experience_id')
    assert local.call_count==remote.call_count==bridge._execute_motor_plan.call_count==1
    # Simulated restart: discard bridge/session, reopen the same existing journal.
    monkeypatch.undo()
    monkeypatch.setenv('BRAINNET_FREE_TEACHER','1')
    monkeypatch.delenv('OPENROUTER_API_KEY',raising=False)
    fresh,local,remote=make_bridge(monkeypatch,tmp_path,UNSUPPORTED,AssertionError('offline'),VERIFIED)
    second=execute(fresh,'Inicie o Chrome')
    assert second['motor_source']=='VERIFIED_TEACHER_MEMORY'
    assert fresh._execute_motor_plan.call_count==1
    local.assert_not_called()
    remote.assert_not_called()


@pytest.mark.parametrize('receipt',[
    {'status':'GOAL_UNVERIFIED','dispatched':True,'reply':'uncertain'},
    {'status':'ACTION_BLOCKED','dispatched':False,'reply':'blocked'},
    {**VERIFIED,'dispatched':False},
    {**VERIFIED,'context_window':{**VERIFIED['context_window'],'app':'firefox.exe'}},
])
def test_failed_or_wrong_or_preexisting_effect_never_teaches(enabled,monkeypatch,tmp_path,receipt):
    model=inference.FREE_MOTOR_MODELS[0]
    bridge,local,remote=make_bridge(monkeypatch,tmp_path,UNSUPPORTED,[response(model)],receipt)
    result=execute(bridge,'Abra Chrome')
    assert not result.get('experience_id')
    assert not result.get('motor_experience')
    bridge._cognitive_context.record.assert_not_called()
    assert not (tmp_path/'experience_journal.db').exists()
    assert local.call_count==remote.call_count==bridge._execute_motor_plan.call_count==1


def test_local_success_or_dispatch_uncertainty_never_calls_teacher(enabled,monkeypatch,tmp_path):
    local_plan='{"intent_type":"atomic","step":{"action":"open_app","target":"chrome"}}'
    bridge,local,remote=make_bridge(monkeypatch,tmp_path,local_plan,AssertionError('no retry'),
                                    {'status':'GOAL_UNVERIFIED','dispatched':True,'reply':'uncertain'})
    assert execute(bridge,'Abra Chrome')['status']=='GOAL_UNVERIFIED'
    remote.assert_not_called()
    assert bridge._execute_motor_plan.call_count==1
