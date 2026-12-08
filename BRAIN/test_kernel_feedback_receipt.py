"""Exercise the checked-in feedback branch without desktop, DB, or LLM."""
import ast
import logging
import re
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest


def feedback_branch(positive=False):
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    marker="p_norm in ('/certo'," if positive else "p_norm.startswith(('/report',"
    condition=next(n for n in ast.walk(tree) if isinstance(n,ast.If)
                   and ast.unparse(n.test).startswith(marker))
    resolver=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
                  and n.name=='_scoped_feedback_event')
    template=ast.parse("def feedback(self,prompt_raw,p_norm):\n    pass")
    template.body[0].body=[condition]
    ns={'re':re,'logger':logging.getLogger('feedback_fixture')}
    template.body.append(resolver)
    exec(compile(ast.fix_missing_locations(template),'feedback_branch','exec'),ns)
    def run(host,*args):
        host._scoped_feedback_event=lambda:ns['_scoped_feedback_event'](host)
        return ns['feedback'](host,*args)
    return run


def scoped_host(blackbox, **kwargs):
    event={'task_id':'fixture-task','task':'tarefa teste','chat_scope':'a','status':'FAILED'}
    return NS(_kernel=NS(blackbox=blackbox,pdag=kwargs.get('pdag',Mock())),
              _last_executed_task='tarefa teste',_last_task_event=event,_active_workspace_chat='a')


@pytest.mark.parametrize('receipt,expected',[
    ({'penalty_state':'PENALTY_APPLIED'},'PENALTY_APPLIED'),
    ({'penalty_state':'NOT_FOUND'},'NOT_FOUND'),
    ({'penalty_state':'UNAVAILABLE'},'UNAVAILABLE'),
    ({'penalty_state':'INSUFFICIENT_EVIDENCE'},'UNAVAILABLE'),
    (None,'UNAVAILABLE')])
def test_feedback_reports_only_confirmed_penalty(receipt,expected):
    blackbox=Mock()
    blackbox.registrar_falha_e_punir.return_value=receipt
    pdag=Mock()
    b=scoped_host(blackbox,pdag=pdag)
    result=feedback_branch()(b,'/falha teste','/falha teste')
    assert result['status']==expected
    assert result['penalty_confirmed'] is (expected=='PENALTY_APPLIED')
    assert not result['dispatched'] and not result['goal_verified']
    assert result['feedback_source']=='HUMAN_REPORT'
    blackbox.registrar_falha_e_punir.assert_called_once()
    assert blackbox.registrar_falha_e_punir.call_args.kwargs['intencao_original']=='tarefa teste'
    blackbox.disparar_auto_cura.assert_not_called()
    assert not pdag.mock_calls


def test_no_previous_task_does_not_invent_target():
    blackbox=Mock()
    b=NS(_kernel=NS(blackbox=blackbox),_last_executed_task=None)
    r=feedback_branch()(b,'/falha teste','/falha teste')
    assert r['status']=='TARGET_REQUIRED'
    assert not blackbox.mock_calls


def test_feedback_error_does_not_claim_persistence():
    blackbox=Mock()
    blackbox.registrar_falha_e_punir.side_effect=RuntimeError('storage unavailable')
    b=scoped_host(blackbox)
    r=feedback_branch()(b,'/falha teste','/falha teste')
    assert r['status']=='UNAVAILABLE' and not r['penalty_confirmed']
    blackbox.disparar_auto_cura.assert_not_called()


@pytest.mark.parametrize('positive',[False,True])
@pytest.mark.parametrize('mode',['different_chat','started','missing_scope','different_task','no_task'])
def test_feedback_refuses_unbound_attempt(positive,mode):
    blackbox=Mock()
    b=scoped_host(blackbox)
    if mode=='different_chat':b._active_workspace_chat='b'
    elif mode=='started':b._last_task_event['status']='STARTED'
    elif mode=='missing_scope':b._last_task_event.pop('chat_scope')
    elif mode=='different_task':b._last_task_event['task']='outra'
    else:b._last_task_event=None
    cmd='/certo' if positive else '/falha'
    r=feedback_branch(positive)(b,cmd,cmd)
    assert r['status']=='TARGET_REQUIRED' and not r['dispatched']
    assert not blackbox.mock_calls and not b._kernel.pdag.mock_calls


def test_positive_attestation_does_not_write_or_claim_learning():
    blackbox=Mock()
    b=scoped_host(blackbox)
    r=feedback_branch(True)(b,'/certo','/certo')
    assert r['status']=='ATTESTED_ONLY' and r['feedback_task_id']=='fixture-task'
    assert not r['reinforcement_confirmed'] and not r['goal_verified']
    assert not r['dispatched'] and not r['execution_authorized']
    assert not blackbox.mock_calls and not b._kernel.pdag.mock_calls


def test_activation_invalidates_feedback_and_diagnosis_uses_scoped_event():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
            and n.name=='workspace_chat_activate')
    guard=next(n for n in ast.walk(fn) if isinstance(n,ast.If)
               and 'chat_id != getattr' in ast.unparse(n.test))
    assignments={ast.unparse(target):ast.unparse(n.value) for n in guard.body
                 if isinstance(n,ast.Assign) for target in n.targets}
    assert assignments['self._last_task_event']=='None'
    assert assignments['self._last_executed_task']=="''"
    diagnostic=next(n for n in ast.walk(tree) if isinstance(n,ast.If)
                    and 'o que deu errado' in ast.unparse(n.test))
    source=ast.unparse(diagnostic)
    assert 'self._scoped_feedback_event()' in source
    assert 'buffer_circular' not in source
