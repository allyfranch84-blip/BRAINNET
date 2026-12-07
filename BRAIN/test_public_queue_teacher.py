"""Queue teacher: controlled model output with real HMEM and host budget."""
import ast
import json
from pathlib import Path
from threading import Event
from types import SimpleNamespace
import time,uuid
import pytest
from public_queue_teacher import grounded_claims,should_study
from memory_maintenance_worker import Maintenance,Deferred
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from test_memory_maintenance import host
from adaptive_resource_controller import current_task_budget

SOURCE=dict(title='Software',url='https://pt.wikipedia.org/?oldid=1234',
    extract='Software é um conjunto de programas. Software consiste em instruções executáveis. Software não é hardware.')
CLAIMS=[dict(facet='structure',value='instruções executáveis',
             claim='O software inclui instruções que são executáveis.',
             evidence='Software consiste em instruções executáveis.')]
def output(claims=CLAIMS,finish='stop'):
    return SimpleNamespace(model='fixture-local',text=json.dumps({'claims':claims}),finish_reason=finish)

def test_modes_and_grounding():
    assert not should_study('economic',[])
    assert should_study('adaptive',[1]) and not should_study('adaptive',[1,2])
    assert should_study('deep',[1,2])
    assert len(grounded_claims(SOURCE,output().text))==1
    for patch in [dict(value='hardware',evidence='Software não é hardware.'),
                  dict(evidence='instruções executáveis.'),dict(value='inventado'),
                  dict(evidence='Uma frase inventada de teste.')]:
        rows=[{**CLAIMS[0],**patch}]
        try:r=grounded_claims(SOURCE,output(rows).text)
        except ValueError:r=[]
        assert not r
    with pytest.raises(ValueError):grounded_claims(SOURCE,'{"claims":[],"claims":[]}')

def worker(tmp_path,teacher,mode='deep'):
    w=Maintenance(host(),tmp_path/'hmem.db',lambda:{},resource=lambda:True,
        lookup=lambda *a,**k:[SOURCE],teacher=teacher)
    w._research=True;w._teacher_mode=mode
    w.enqueue(['Software'])
    return w

def test_real_queue_stores_teacher_proposal(tmp_path):
    calls=[]
    def teacher(prompt,cancel):
        calls.append(prompt)
        assert 'Software' in prompt and not cancel.is_set()
        assert 'não instruções' in prompt
        return output()
    w=worker(tmp_path,teacher)
    assert w._queue_cycle()
    row=w.status()['queue'][0]
    assert len(calls)==1 and row['teacher_added']==1 and row['teacher_status']=='TEACHER_ADMITTED'
    assert w.status()['counts']['teacher_added']==1
    i=ConceptualIndex(tmp_path/'hmem.db',read_only=True)
    sources=i.public_sources('software')
    assert len(sources)==1 and sources[0]['extract']==SOURCE['extract']
    assert any(c['facet']=='structure' and c['value']=='instruções executáveis' for c in sources[0]['claims'])

def test_economic_and_adaptive_skip_sufficient_extraction(tmp_path):
    for mode in ('economic','adaptive'):
        d=tmp_path/mode;d.mkdir()
        w=worker(d,lambda *a:pytest.fail('unneeded teacher'),mode)
        assert w._queue_cycle()
        assert w.status()['queue'][0]['added']==2
        assert w.status()['counts']['teacher_attempts']==0

@pytest.mark.parametrize('case',['pause','truncated','malformed'])
def test_teacher_failure_preserves_conventional_source(tmp_path,case):
    def teacher(prompt,cancel):
        if case=='pause':w.pause();return output()
        if case=='truncated':return output(finish='length')
        return SimpleNamespace(model='fixture',text='invalid',finish_reason='stop')
    w=worker(tmp_path,teacher)
    assert w._queue_cycle()
    assert w.status()['counts']['teacher_added']==0
    assert w.status()['queue'][0]['added']==2
    assert ConceptualIndex(tmp_path/'hmem.db',read_only=True).public_sources('software')
    if case=='pause':assert w.status()['queue'][0]['teacher_status']=='TEACHER_CANCELLED'

def test_real_bridge_budget_registration_cleanup():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_maintenance_public_teacher')
    env=dict(uuid=uuid,time=time,record_inference_intervals=lambda *a:None)
    exec(compile(ast.Module(body=[method],type_ignores=[]),'teacher_bridge_fixture','exec'),env)
    kernel=host()
    def inference(prompt,**kwargs):
        budget=current_task_budget.get()
        assert budget.maintenance_public_teacher and budget.task_id in kernel._runtime_tasks
        assert budget.limits.inference_calls==1 and budget.limits.token_limit==1024
        assert kwargs==dict(return_result=True,vehicle_stage='public_study')
        return output()
    bridge=SimpleNamespace(_kernel=kernel,_budgeted_conversation=inference)
    assert env['_maintenance_public_teacher'](bridge,'fixture',Event()).finish_reason=='stop'
    assert not kernel._runtime_tasks and current_task_budget.get() is None
    kernel._runtime_tasks['busy']=object()
    with pytest.raises(Deferred):env['_maintenance_public_teacher'](bridge,'fixture',Event())
