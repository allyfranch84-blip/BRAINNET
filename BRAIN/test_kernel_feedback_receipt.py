"""Exercise the checked-in feedback branch without desktop, DB, or LLM."""
import ast
import logging
import re
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest


def feedback_branch():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    condition=next(n for n in ast.walk(tree) if isinstance(n,ast.If)
                   and isinstance(n.test,ast.Call)
                   and ast.unparse(n.test).startswith("p_norm.startswith(('/report',"))
    template=ast.parse("def feedback(self,prompt_raw,p_norm):\n    pass")
    template.body[0].body=[condition]
    ns={'re':re,'logger':logging.getLogger('feedback_fixture')}
    exec(compile(ast.fix_missing_locations(template),'feedback_branch','exec'),ns)
    return ns['feedback']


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
    b=NS(_kernel=NS(blackbox=blackbox,pdag=pdag),_last_executed_task='tarefa teste')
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
    b=NS(_kernel=NS(blackbox=blackbox),_last_executed_task='tarefa teste')
    r=feedback_branch()(b,'/falha teste','/falha teste')
    assert r['status']=='UNAVAILABLE' and not r['penalty_confirmed']
    blackbox.disparar_auto_cura.assert_not_called()
