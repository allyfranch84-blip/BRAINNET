import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from genisis_continuity import SelfContinuity,visual_feedback,catalog_preflight

def facts(state='SAMPLING'):
    return {'profile':'minimal','configured_model':'qwen:1b','vision.status':state,
            'components.visão':'INSTANTIATED','private_text':'never persist'}

def test_restart_in_separate_process_uses_same_hmem(tmp_path):
    path=tmp_path/'hmem_memory.db'
    with sqlite3.connect(path) as con:
        con.execute('CREATE TABLE hmem_nodes (node_id TEXT PRIMARY KEY)')
        con.execute("INSERT INTO hmem_nodes VALUES ('existing')")
    a=SelfContinuity(path)
    first=a.observe(facts(),source='IDLE')
    assert first['baseline'] and first['revision']==1
    code=("import sys,json;from genisis_continuity import SelfContinuity;"
          "s=SelfContinuity(sys.argv[1]);"
          "print(json.dumps(s.observe({'profile':'minimal','configured_model':'qwen:1b',"
          "'vision.status':'STOPPED','components.visão':'INSTANTIATED'},source='IDLE')))")
    run=subprocess.run([sys.executable,'-c',code,str(path)],cwd=Path(__file__).resolve().parent,
                       capture_output=True,text=True,check=True,timeout=20)
    b=json.loads(run.stdout)
    assert b['resumed'] and b['sessions']==2 and b['revision']==2
    assert {'property':'vision.status','before':'SAMPLING','now':'STOPPED'} in b['changes']
    with sqlite3.connect(path) as con:
        assert con.execute('SELECT node_id FROM hmem_nodes').fetchone()==('existing',)
        raw=con.execute('SELECT payload FROM hmem_self_continuity').fetchone()[0]
    assert 'never persist' not in raw and 'private_text' not in raw

def test_stable_revision_bounded_and_fails_closed(tmp_path):
    p=tmp_path/'hmem_memory.db';s=SelfContinuity(p)
    assert s.observe(facts())['revision']==s.observe(facts())['revision']==1
    for i in range(45):s.observe(facts('STOPPED' if i%2==0 else 'SAMPLING'),outcome='CONVERSATION')
    assert s.summary()['history_count']==32 and s.summary()['outcome_count']==45
    with sqlite3.connect(p) as con:con.execute("UPDATE hmem_self_continuity SET payload='{}'")
    assert s.observe(facts()) is None and s.summary()['persistence']=='UNAVAILABLE'
    with sqlite3.connect(p) as con:assert con.execute('SELECT payload FROM hmem_self_continuity').fetchone()[0]=='{}'

def test_learned_failure_survives_restart_but_requires_fresh_catalog(tmp_path):
    path=tmp_path/'hmem_memory.db';a=SelfContinuity(path)
    goal={'situated_goal':{'visual_model':'test:3b','visual_status':'VISUAL_UNAVAILABLE',
                         'visual_diagnostic':{'stage':'INFERENCE','http_status':404}}}
    a.observe(facts(),outcome='TARGET_REQUIRED',visual=visual_feedback(goal))
    b=SelfContinuity(path);b.observe(facts())
    assert b.needs_catalog_check('test:3b') and not b.needs_catalog_check('other:3b')
    budget=SimpleNamespace(check_active=Mock(),deadline_monotonic=time.monotonic()+10)
    probe=Mock(return_value={'status':'MODEL_MISSING'})
    assert catalog_preflight(b,'test:3b','http://localhost:11435/api/chat',budget,probe=probe)=='MODEL_MISSING'
    assert probe.call_count==1
    probe.return_value={'status':'MODEL_PRESENT'}
    assert catalog_preflight(b,'test:3b','http://localhost:11435/api/chat',budget,probe=probe)=='MODEL_PRESENT'
    goal['situated_goal']['genisis_catalog']='MODEL_PRESENT'
    goal['situated_goal']['visual_diagnostic']={}
    b.observe(facts(),outcome='OBSERVED',visual=visual_feedback(goal))
    assert not b.needs_catalog_check('test:3b')
    assert catalog_preflight(b,'test:3b','http://localhost:11435/api/chat',budget,probe=probe) is None

def test_failure_without_real_inference_not_learned(tmp_path):
    a=SelfContinuity(tmp_path/'hmem_memory.db')
    r={'situated_goal':{'visual_model':'test:3b','visual_status':'VISUAL_UNAVAILABLE',
                       'visual_diagnostic':{'stage':'CAPTURE','http_status':404}}}
    a.observe(facts(),outcome='TARGET_REQUIRED',visual=visual_feedback(r))
    assert not a.needs_catalog_check('test:3b')


def test_structural_learning_only_after_two_observed_focus_effects(tmp_path):
    from genisis_continuity import structural_feedback
    from situated_desktop_intent import control_resolution
    p=tmp_path/'hmem_memory.db';a=SelfContinuity(p)
    g={'goal':'focus_field','target_role':'text_entry','target_concept':'message_composer',
        'effect_verified':True,'focus_requested':True,'window_verified':True,'control_verified':True,
        'physical_input_dispatched':False,'functional_fusion':{'concept':'message_composer','reobserved':True,'sources':['UIA']}}
    r={'status':'EFFECT_VERIFIED','dispatched':True,'situated_goal':g}
    a.observe(facts(),structural=structural_feedback(r))
    assert not a.learned_function('message_composer')
    a.observe(facts(),structural=structural_feedback(r))
    b=SelfContinuity(p);b.observe(facts())
    assert b.learned_function('message_composer') and not b.learned_function('search_query')
    goal={'action':'locate_control','target':'campo de mensagem','target_role':'text_entry','target_concept':'message_composer'}
    row={'name':'','type':'EditControl','roles':['text_entry'],'keyboard_focusable':True,'is_password':False,'value_readonly':False,'runtime_id':(3,),'point':(40,20)}
    assert control_resolution(goal,{'c0':row},learned_unique=True)['method']=='UIA_LEARNED_UNIQUE_FUNCTION'
    assert control_resolution({**goal,'action':'focus_field'},{'c0':row},learned_unique=True)['method']=='LLM_CONTROL_SELECTION'
    assert control_resolution(goal,{'c0':row,'c1':row},learned_unique=True)['method']=='LLM_CONTROL_SELECTION'
    assert control_resolution(goal,{'c0':row},learned_unique=False)['method']=='LLM_CONTROL_SELECTION'
    assert control_resolution(goal,{'c0':{**row,'is_password':True}},learned_unique=True)['method']=='LLM_CONTROL_SELECTION'
    assert control_resolution(goal,{'c0':{**row,'keyboard_focusable':False}},learned_unique=True)['method']=='LLM_CONTROL_SELECTION'
    b.observe(facts(),structural=structural_feedback({'status':'TARGET_CHANGED','situated_goal':{**g,'control_resolution':'UIA_LEARNED_UNIQUE_FUNCTION'}}))
    assert not b.learned_function('message_composer')
    assert structural_feedback({**r,'dispatched':False}) is None

def test_history_recovered_and_cannot_mutate_store(tmp_path):
    from genisis_self import report_history
    p=tmp_path/'hmem_memory.db';a=SelfContinuity(p)
    a.observe(facts())
    a.observe(facts('STOPPED'))
    b=SelfContinuity(p);b.observe(facts('STOPPED'))
    r=report_history(SimpleNamespace(_genisis_continuity=b))
    assert r['status']=='OBSERVED' and 'SAMPLING' in r['reply'] and 'STOPPED' in r['reply']
    r['self_history'].clear()
    assert len(b.history())==2
