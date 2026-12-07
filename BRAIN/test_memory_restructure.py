"""Real SQLite fixture, actual W7d composition and extracted bridge methods.

No live user database, GUI, Kernel import or sensor. Bridge methods are
compiled from the checked-out source with controlled host/permission fixtures.
"""
import ast
import hashlib
import threading
from pathlib import Path
from types import SimpleNamespace
import logging
import pytest
from moac_conceptual_memory import ConceptualIndex
from memory_restructure import review,preferences
from wave_auxiliary_budget import WaveAuxiliaryBudget

SCOPE='review-fixture'
OTHER='other-fixture'

def store(index,n,s,p,o,scope=SCOPE,polarity='positive',qualifier=None):
    text=f'{s} {p} {o}.'
    roles=dict(subject=s,predicate=p,object=o,polarity=polarity)
    if qualifier:roles['qualifier']=qualifier
    index.ingest(scope,kind='document',reference=f'ac01:fixture:{n}',label='fixture',
                 text=text,proposals=[dict(kind='relation',roles=roles,gloss='',
                                          start=0,end=len(text))])

@pytest.fixture
def db(tmp_path):
    p=tmp_path/'hmem_memory.db';index=ConceptualIndex(p)
    for i,(s,pred,o) in enumerate([('lapis','has_part','grafite'),('lapis','has_function','escrita'),
                                    ('pincel','has_part','cerdas'),('pincel','has_function','pintura')]):
        store(index,i,s,pred,o)
    store(index,100,'pincel','has_function','secret-other',scope=OTHER)
    return p,index

def run(db,level='reduced',**kwargs):
    path,_=db
    return review(ConceptualIndex(path,read_only=True),SCOPE,level,
                  check=kwargs.pop('check',lambda:None),scope_allowed=kwargs.pop('scope_allowed',lambda s:s==SCOPE),
                  clock=kwargs.pop('clock',lambda:0.),**kwargs)

def test_actual_index_and_cross_scope_preserve_original_bytes(db):
    p,index=db;before=hashlib.sha256(p.read_bytes()).digest()
    out=run(db)
    assert out['status']=='PREVIEW_READY'
    assert out['units']==4 and out['candidate_count']==1 and out['pairs_examined']==1
    prop=out['proposals'][0]
    assert prop['concepts']==['lapis','pincel']
    assert {m['predicate'] for m in prop['correspondences']}=={'has_part','has_function'}
    for m in prop['correspondences']:
        for prem in m['premises']:
            assert prem['scope']==SCOPE
            assert index.evidence(SCOPE,prem['unit_id'])
    assert 'secret-other' not in repr(out)
    assert not out['memory_written'] and not out['facts_verified']
    assert hashlib.sha256(p.read_bytes()).digest()==before
    assert run(db)==out
    assert run(db,scope_allowed=lambda _:False)['status']=='SCOPE_REJECTED'

@pytest.mark.parametrize('polarity,qualifier',[('negative',None),('positive','conditional')])
def test_conflict_or_qualification_blocks_concept(db,polarity,qualifier):
    store(db[1],9,'lapis','has_part','grafite',polarity=polarity,qualifier=qualifier)
    out=run(db)
    assert out['status']=='NO_SUPPORTED_PATTERN' and not out['proposals']

def test_scope_limit_and_normal_level(db):
    for i in range(13):
        store(db[1],1000+i,'n'+str(i),'has_part','v'+str(i))
    assert run(db)['status']=='WINDOW_LIMIT'
    out=run(db,'normal')
    assert out['status']=='PREVIEW_READY' and out['units']==17

def test_time_and_revocation(db):
    times=iter([0.,.011])
    assert run(db,clock=lambda:next(times,.011))['status']=='TIME_LIMIT'
    n=[0]
    def allow(s):
        n[0]+=1
        return n[0]<4
    assert run(db,scope_allowed=allow)['status']=='SCOPE_REJECTED'

def test_preferences_fail_closed():
    assert preferences({})=={'mode':'off','level':'reduced'}
    assert preferences({'memory_restructure_mode':[],'memory_restructure_level':[]})=={'mode':'off','level':'reduced'}

def bridge(db,monkeypatch):
    import workspace_chat_archive as archive
    monkeypatch.setattr(archive,'concept_scope_available',lambda s:s==SCOPE)
    path,_=db;config={}
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    names={'workspace_memory_restructure_settings','_memory_restructure_preview','workspace_memory_restructure'}
    methods=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name in names]
    assert len(methods)==3
    env={'_load_app_config':lambda:dict(config),'_save_app_config':lambda c:config.update(c),
         'logger':logging.getLogger('fixture'),'__file__':str(path.with_name('BRAINNET.py'))}
    exec(compile(ast.Module(body=methods,type_ignores=[]),'bridge_fixture','exec'),env)
    host=type('Host',(),{n:env[n] for n in names})()
    host._active_workspace_chat=SCOPE
    host._kernel=SimpleNamespace(_runtime_task_lock=threading.RLock(),_runtime_tasks={},
        vsa=SimpleNamespace(wave_monitor=SimpleNamespace(auxiliary=WaveAuxiliaryBudget(task_reader=lambda:None))))
    return host,config,tree

def test_real_bridge_controls_and_gate(db,monkeypatch):
    host,config,tree=bridge(db,monkeypatch)
    assert host.workspace_memory_restructure()['status']=='DISABLED'
    assert host.workspace_memory_restructure_settings('manual','reduced')['ok']
    assert host.workspace_memory_restructure_settings('invalid','normal')['ok'] is False
    assert config['memory_restructure_mode']=='manual'
    assert host._memory_restructure_preview(SCOPE,automatic=True)['status']=='DISABLED'
    assert host.workspace_memory_restructure()['status']=='PREVIEW_READY'
    host._kernel._runtime_tasks={'other':object()}
    assert host.workspace_memory_restructure()['status']=='DEFERRED'
    host._kernel._runtime_tasks={}
    assert host.workspace_memory_restructure_settings('auto','normal')['ok']
    assert host._memory_restructure_preview(SCOPE,automatic=True)['status']=='PREVIEW_READY'
    host._active_workspace_chat=OTHER
    assert host.workspace_memory_restructure()['status']=='SCOPE_REJECTED'

def test_automatic_consumer_branch_and_trace(db,monkeypatch):
    host,config,tree=bridge(db,monkeypatch)
    host.workspace_memory_restructure_settings('auto','reduced')
    # Execute the actual post-acquisition if-statement from send_command
    # with an isolated task budget and event sink, not the full Kernel.
    nodes=[n for n in ast.walk(tree) if isinstance(n,ast.If) and
           any(isinstance(k,ast.Constant) and k.value=='memory_review' for k in ast.walk(n))]
    node=min(nodes,key=lambda n:n.end_lineno-n.lineno)
    # Smallest if is the auto preference check; verify parent added guard.
    parent=[n for n in nodes if n.lineno<node.lineno and 'concept_acquisition' in ast.unparse(n.test)]
    assert parent
    node=min(parent,key=lambda n:n.end_lineno-n.lineno)
    events=[]
    host._push_event=lambda name,detail:events.append((name,detail))
    task=SimpleNamespace(task_id='fixture-task',check_active=lambda:None,cancellation_event=threading.Event())
    host._kernel._runtime_tasks={task.task_id:task}
    import time
    env={'self':host,'command_chat_scope':SCOPE,'task_budget':task,'time':time,
         '_load_app_config':lambda:config,'logger':logging.getLogger('fixture'),
         'result':{'concept_acquisition':{'added':1}}}
    exec(compile(ast.Module(body=[node],type_ignores=[]),'auto_fixture','exec'),env)
    assert env['result']['memory_restructure']['status']=='PREVIEW_READY'
    assert 'proposals' not in env['result']['memory_restructure']
    assert events[0][0]=='aios:reasoning' and events[0][1]['kind']=='memory_review'
    assert 'lapis' not in repr(events)
    env['result']={'concept_acquisition':{'added':0}};events.clear()
    exec(compile(ast.Module(body=[node],type_ignores=[]),'auto_fixture','exec'),env)
    assert not events and 'memory_restructure' not in env['result']
