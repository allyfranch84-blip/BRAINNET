"""Focal consumer contract tests for the C1 handoff; no desktop or model."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest

from inference_backend import InferenceResult


def source():
    return ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))


def stream_fragments():
    node=next(n for n in ast.walk(source()) if isinstance(n,ast.FunctionDef)
              and n.name=='_budgeted_conversation')
    reads=[n for n in ast.walk(node) if isinstance(n,ast.If) and
           ast.unparse(n.test)=="fragment['channel'] == 'OPERATIONAL'" and
           any(isinstance(x,ast.Name) and x.id=='reported_input_tokens' and
               isinstance(x.ctx,ast.Store) for x in ast.walk(n))]
    constructors=[n for n in ast.walk(node) if isinstance(n,ast.Call)
                  and isinstance(n.func,ast.Name) and n.func.id=='InferenceResult']
    assert len(reads)==len(constructors)==4
    assert all(isinstance(n.args[5],ast.Name) and n.args[5].id=='reported_input_tokens'
               for n in constructors)
    return reads,constructors


@pytest.mark.parametrize('count,expected',[(0,0),(128,128),(None,None),(True,None),(-1,None),('3',None)])
def test_all_four_stream_consumers_preserve_input_independently(count,expected):
    reads,constructors=stream_fragments()
    for read in reads:
        ns={'fragment':{'channel':'OPERATIONAL','finish_reason':'stop','input_tokens':count,'output_tokens':7},
            'reported_tokens':None,'reported_input_tokens':None}
        exec(compile(ast.fix_missing_locations(ast.Module(body=read.body,type_ignores=[])),
                     'terminal_contract','exec'),ns)
        assert ns['reported_tokens']==7 and ns['reported_input_tokens']==expected
        assert ns['finish_reason']=='stop'
    for ctor in constructors:
        ns={'InferenceResult':InferenceResult,'budget':NS(task_id='fixture'),'model':'fixture',
            'chunks':['test'],'reported_tokens':7,'reported_input_tokens':expected,'finish_reason':'stop'}
        r=eval(compile(ast.fix_missing_locations(ast.Expression(body=ctor)),'result_contract','eval'),ns)
        assert r.input_tokens==expected and r.output_tokens==7


def memory_consumer(reader,monkeypatch):
    branch=next(n for n in ast.walk(source()) if isinstance(n,ast.If)
                and ast.unparse(n.test)=="p_norm.startswith('/memory read ')")
    node=ast.parse('def consume(prompt_raw,p_norm):\n    pass')
    node.body[0].body=[branch]
    monkeypatch.setitem(sys.modules,'memory_recall',NS(read_record=reader))
    ns={'__file__':__file__,'current_task_budget':NS(get=lambda:'fixture-budget')}
    exec(compile(ast.fix_missing_locations(node),'memory_contract','exec'),ns)
    return ns['consume']


@pytest.mark.parametrize('provenance',[
    {'status':'OBSERVED','route_version':3,'route_spec_sha256':'a'*64},
    {'status':'OBSERVED','route_version':3,'route_spec_sha256':None},
    {'status':'UNAVAILABLE'}])
def test_history_receipt_exposed_without_live_authority(monkeypatch,provenance):
    reader=Mock(return_value={'status':'OBSERVED','label':'fixture','id':'x','payload':'{}',
                             'truncated':False,'route_provenance':provenance})
    cmd='/memory read pdag_nodes x'
    out=memory_consumer(reader,monkeypatch)(cmd,cmd)
    assert out['status']=='OBSERVED' and not out['dispatched']
    assert out['route_provenance']=={**provenance,'live_context_verified':False,'execution_authorized':False}
    assert reader.call_args.kwargs['budget']=='fixture-budget'
    if provenance['status']=='OBSERVED':
        assert 'Versão histórica armazenada: 3' in out['reply']
    else:assert 'indisponível' in out['reply']


def test_inconclusive_read_does_not_expose_provenance(monkeypatch):
    reader=Mock(return_value={'status':'INCONCLUSIVE','route_provenance':{'route_version':3}})
    cmd='/memory read pdag_nodes x'
    out=memory_consumer(reader,monkeypatch)(cmd,cmd)
    assert out['status']=='INCONCLUSIVE' and not out['dispatched']
    assert 'route_provenance' not in out


def generic_consumer():
    import re
    from role_binding import abstract_app_demonstration, substitute_slots
    tree=ast.parse(Path(__file__).with_name('concept_cortex.py').read_text(encoding='utf-8-sig'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
                and n.name=='instantiate_generic_opening')
    method.decorator_list=[]
    ns=dict(re=re,abstract_app_demonstration=abstract_app_demonstration,substitute_slots=substitute_slots)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),
                 'generic_consumer','exec'),ns)
    return ns['instantiate_generic_opening']


def generic_fixture():
    from role_binding import abstract_app_demonstration
    feedback={'lambda_obs':1,'ncd_real':.1,'observed_hwnd':77}
    return abstract_app_demonstration([
        {'acao':'HOTKEY','keys':['win'],'feedback':dict(feedback)},
        {'acao':'TYPE','text':'fixture','feedback':dict(feedback)},
        {'acao':'HOTKEY','keys':['enter'],'feedback':dict(feedback)}], 'fixture')


def test_generic_consumer_reuses_one_durable_read_without_mutation(tmp_path):
    from pdag_engine import MyelinatedPDAGEngine
    import sqlite3
    from contextlib import closing
    path=tmp_path/'core1_pdag.db'
    pdag=MyelinatedPDAGEngine(str(path),dim=16,max_nodes=8)
    try:
        template=generic_fixture()
        assert pdag.record_demonstration('trajectory:abrir_app_generico','abrir_app_generico',template)
        assert pdag.flush_pending_writes(5.)
        with closing(sqlite3.connect(path)) as c:before=tuple(c.iterdump())
        provider=Mock(wraps=pdag)
        out=generic_consumer()(provider,'fixture2')
        assert out['pipeline']['passos'][1]['text']=='fixture2'
        assert out['template']['passos'][1]['text']=='{APP_ALVO}'
        provider.find_objective_path.assert_called_once_with('abrir_app_generico',teacher_only=True)
        provider.is_verified_demonstration.assert_not_called()
        provider.find_myelinated_path.assert_not_called()
        with closing(sqlite3.connect(path)) as c:assert tuple(c.iterdump())==before
        assert pdag.apply_user_report_penalty('abrir_app_generico','fixture')['status']=='PENALTY_APPLIED'
        assert generic_consumer()(pdag,'fixture2') is None
    finally:pdag.close()


@pytest.mark.parametrize('bad',[
    {'teacher_verified':False},{'is_myelinated':False},{'route_version':True},
    {'route_spec_sha256':None},{'execution_authorized':True},
    {'context_revalidation_required':False},{'context_key':'other'},
    {'source':'approximate'}])
def test_generic_consumer_refuses_inconsistent_receipt(bad):
    meta={'teacher_verified':True,'is_myelinated':True,'route_version':1,
          'route_spec_sha256':'a'*64,'execution_authorized':False,
          'context_revalidation_required':True,'context_key':'trajectory:abrir_app_generico',
          'source':'exact_objective_read'}
    p=Mock()
    p.find_objective_path.return_value={**generic_fixture(),'__meta__':{**meta,**bad}}
    assert generic_consumer()(p,'fixture2') is None
    p.find_objective_path.assert_called_once_with('abrir_app_generico',teacher_only=True)
    p.find_myelinated_path.assert_not_called()
