from types import SimpleNamespace
import pytest
from editor_generation import generate_project, ProjectRejected


def response(text, reason='stop'):
    return SimpleNamespace(text=text, finish_reason=reason, model='coder', output_tokens=20)


def test_two_files_context_and_model():
    calls=[]
    def infer(prompt, model):
        calls.append((prompt,model))
        return response('def f(): return 1' if len(calls)==1 else 'from solution import f\ndef test_f(): assert f()==1')
    d=generate_project('pedido',infer,lambda:None)
    assert len(calls)==2 and calls[1][1]=='coder' and 'def f(): return 1' in calls[1][0]
    assert d['syntax']=='AST_VALID' and d['tests_executed'] is False


def test_repair_once():
    values=iter([response('def f('),response('```python\ndef f(): return 1\n```'),response('from solution import f\ndef test_f(): assert f()==1')])
    d=generate_project('pedido',lambda p,m:next(values),lambda:None)
    assert [a['status'] for a in d['generation_attempts']]==['INVALID_PYTHON','AST_VALID','AST_VALID']


def test_truncation_not_accepted():
    calls=[]
    def infer(p,m):
        calls.append(p)
        return response('x=1','length')
    with pytest.raises(ProjectRejected,match='MODULE:TRUNCATED'):
        generate_project('pedido',infer,lambda:None)
    assert len(calls)==2


def test_missing_import_rejected():
    values=iter([response('x=1'),response('assert True'),response('assert True')])
    with pytest.raises(ProjectRejected,match='TESTS:SOLUTION_IMPORT_REQUIRED'):
        generate_project('pedido',lambda p,m:next(values),lambda:None)


def test_cancel_stops_before_inference():
    def check(): raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        generate_project('pedido',lambda p,m:pytest.fail('inference'),check)
