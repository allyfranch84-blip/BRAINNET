"""Synthetic multi-layout fixtures, real functional contract and local graph."""
from unittest.mock import Mock
from types import SimpleNamespace as NS
import time
import pytest
from PIL import Image
from situated_scene_context import native_functional_context,observe_missing_button_labels,functional_prompt_context
from situated_desktop_intent import candidates
from desktop_visual_grounding import locate

def fixture(*,name='Mensagem',button='Enviar',offset=0,scale=1):
    def box(x,y,r,b):return tuple(offset+scale*k for k in (x,y,r,b))
    window={'app':'Unseen.exe','hwnd':10,'pid':20,'started':1.,'rect':box(0,0,1000,800)}
    def row(n,kind,coords,**extra):
        return {'runtime_id':(1,n),'process_id':20,'control_type':kind,'rect':box(*coords),
                'is_offscreen':False,'is_enabled':True,'is_password':False,**extra}
    rows=[row(1,'EditControl',(100,600,750,660),name=name,keyboard_focusable=True,value_readonly=False),
          row(2,'ButtonControl',(760,600,820,660),name=button,invoke_supported=True)]
    controls=candidates(rows,window,{},'','focus_field','text_entry')
    return window,rows,controls

@pytest.mark.parametrize('offset,scale',[(-1800,1),(0,1),(1920,2)])
def test_same_function_different_geometry(offset,scale):
    w,rows,c=fixture(offset=offset,scale=scale)
    f=native_functional_context(w,rows,c)['c0']
    assert f['concept']=='message_composer' and f['sources']==['UIA']
    assert not f['semantic_verified'] and not f['action_authorized']
    assert 'send_affordance' in f['evidence']

def test_text_entry_alone_does_not_prove_composer():
    w,rows,c=fixture(button='Salvar')
    f=native_functional_context(w,rows,c)['c0']
    assert f['concept']!='message_composer'
    w,rows,c=fixture(name='Pesquisa',button='Buscar')
    assert native_functional_context(w,rows,c)['c0']['concept']=='search_query'

def test_button_with_two_competing_fields_does_not_support_either():
    w,rows,c=fixture()
    rows.append({**rows[0],'runtime_id':(1,3),'rect':(100,500,750,560)})
    rows[1]['rect']=(760,560,820,600)
    c=candidates(rows,w,{},'','focus_field','text_entry')
    f=native_functional_context(w,rows,c)
    assert all(v['concept']!='message_composer' for v in f.values())

def test_ocr_button_label_can_supply_missing_relation():
    w,rows,c=fixture(button='')
    f=native_functional_context(w,rows,c)
    assert f['c0']['unlabelled_buttons']==[(1,2)]
    vision=Mock();vision.extrair_texto_e_coordenadas.return_value=[{'texto':'Enviar','x':1,'y':1,'w':40,'h':20,'confianca':.99}]
    cap=Mock(return_value=Image.new('RGB',(60,60)))
    b=Mock(deadline_monotonic=time.monotonic()+30)
    labels=observe_missing_button_labels(w,rows,f,vision,b,capture=cap,owner=lambda *_:True,
                                         valid=lambda *_:True,control_check=lambda *_:{'status':'TARGET_OBSERVED'})
    assert labels=={(1,2):'Enviar'} and cap.call_count==2
    cap.assert_called_with(rows[1]['rect'])
    result=native_functional_context(w,rows,c,ocr_labels=labels)['c0']
    assert result['concept']=='message_composer' and result['sources']==['OCR','UIA']
    assert 'Enviar' not in str(functional_prompt_context({'c0':result}))

@pytest.mark.parametrize('failure',['occluded','changed_pixels','password','overlap'])
def test_ocr_cannot_invent_evidence(failure):
    w,rows,c=fixture(button='')
    f=native_functional_context(w,rows,c)
    if failure=='password':rows[1]['is_password']=True
    if failure=='overlap':rows.append({**rows[0],'runtime_id':(1,3),'rect':rows[1]['rect'],'is_password':True})
    images=[Image.new('RGB',(60,60)),Image.new('RGB',(60,60),'white' if failure=='changed_pixels' else 'black')]
    cap=Mock(side_effect=images);vision=Mock()
    vision.extrair_texto_e_coordenadas.return_value=[{'texto':'Enviar','x':1,'y':1,'w':40,'h':20,'confianca':.99}]
    assert observe_missing_button_labels(w,rows,f,vision,Mock(deadline_monotonic=time.monotonic()+30),
          capture=cap,owner=lambda *_:failure!='occluded',valid=lambda *_:True,
          control_check=lambda *_:{'status':'TARGET_OBSERVED'})=={}
    if failure!='changed_pixels':cap.assert_not_called()

def test_visual_semantics_required_without_memory():
    w,rows,c=fixture()
    monitors={'m0':{'rect':w['rect']}}
    plan={'action':'focus_field','target':'mensagem','target_role':'text_entry','target_concept':'message_composer','monitor':''}
    v=Mock()
    proposal={'found':True,'role':'text_entry','box':[100,750,750,825],'description':'campo',
              'concept':'search_query','context':'search','relations':['search_control'],'absence':'none'}
    v._consultar_visual_json.return_value=proposal
    def cap(box):return Image.new('RGB',(box[2]-box[0],box[3]-box[1]))
    kw=dict(capture=cap,owner=lambda *_:True,valid=lambda *_:True)
    b=Mock(deadline_monotonic=time.monotonic()+60)
    assert locate(w,monitors,plan,v,b,**kw)['status']=='VISUAL_CONCEPT_MISMATCH'
    v._consultar_visual_json.return_value={**proposal,'concept':'message_composer','context':'assistant_chat','relations':['send_control']}
    assert locate(w,monitors,plan,v,b,**kw)['concept']=='message_composer'

def bridge_method(monkeypatch,name):
    import ast
    import os
    import logging
    from pathlib import Path
    from contextvars import ContextVar
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    node=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name==name)
    scope={'os':os,'time':time,'logger':logging.getLogger('fixture'),
           '_shell_browser_for_command':ContextVar('test_shell',default=None)}
    exec(compile(ast.Module(body=[node],type_ignores=[]),'BRAINNET.py:desktop_methods','exec'),scope)
    return scope[name]


def integrated_bridge(monkeypatch,*,field='Mensagem',button='Enviar'):
    import json
    import situated_desktop_intent as native
    import uia_control_executor
    import cognitive_context
    w,rows,c=fixture(name=field,button=button)
    w={**w,'owned':False,'minimized':False}
    topo={'status':'OBSERVED','monitors':[{'id':'DISPLAY1','rect':w['rect'],'primary':True}]}
    snap={'channels':{'windows':{'status':'OBSERVED'}},'windows':[w]}
    b=NS(_window=object(),_chat_history=[],_kernel=NS(perceptual_present=NS(snapshot=lambda:snap),
        eye=NS(scan_uia_properties=Mock(return_value=rows))),_get_global_proprioception=lambda:NS(snapshot=lambda:topo))
    b._budgeted_conversation=Mock(side_effect=[
        NS(text=json.dumps({'action':'focus_field','window':'w0','monitor':'m0','target':'barra de chat',
             'target_role':'text_entry','target_concept':'message_composer'}),finish_reason='stop'),
        NS(text='{"control":"c0"}',finish_reason='stop')])
    b._visual_desktop_target=Mock(return_value={'status':'TARGET_REQUIRED','reply':'no confirmed target'})
    b._move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED',
        'own_cursor':{'window_position_verified':True,'physical_input_dispatched':False,'after':c['c0']['point']}})
    monkeypatch.setattr(native,'same_geometry',lambda _:True)
    focus=Mock(side_effect=[{'status':'TARGET_OBSERVED'},{'status':'EFFECT_VERIFIED','effect_verified':True,'focus_requested':True}])
    monkeypatch.setattr(native,'native_control',focus)
    monkeypatch.setattr(uia_control_executor,'last_input_snapshot',lambda:{'tick':1,'idle_ms':900})
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**kw:{})
    return b,focus,rows


def test_kernel_typed_function_rejects_unrelated_edit_before_focus(monkeypatch):
    from adaptive_resource_controller import current_task_budget
    b,focus,rows=integrated_bridge(monkeypatch,field='Pesquisa',button='Buscar')
    method=bridge_method(monkeypatch,'_translate_desktop_goal')
    token=current_task_budget.set(Mock(deadline_monotonic=time.monotonic()+60))
    try:out=method(b,'No Unseen clique na barra de chat')
    finally:current_task_budget.reset(token)
    assert out['status']=='TARGET_REQUIRED'
    b._move_desktop_cursor.assert_not_called();focus.assert_not_called()
    known=b._visual_desktop_target.call_args.kwargs['known_functions']
    assert next(iter(known.values()))['concept']=='search_query'


@pytest.mark.parametrize('changed',[False,True])
def test_kernel_reobserves_function_before_effect(monkeypatch,changed):
    from adaptive_resource_controller import current_task_budget
    b,focus,rows=integrated_bridge(monkeypatch)
    if changed:b._kernel.eye.scan_uia_properties.side_effect=[rows,[{**rows[0],'name':'Pesquisa'},{**rows[1],'name':'Buscar'}]]
    method=bridge_method(monkeypatch,'_translate_desktop_goal')
    token=current_task_budget.set(Mock(deadline_monotonic=time.monotonic()+60))
    try:out=method(b,'No Unseen clique na barra de chat')
    finally:current_task_budget.reset(token)
    assert b._kernel.eye.scan_uia_properties.call_count==2
    if changed:
        assert out['code']=='FUNCTIONAL_EVIDENCE_CHANGED'
        b._move_desktop_cursor.assert_not_called();focus.assert_not_called()
    else:
        assert out['status']=='EFFECT_VERIFIED' and out['situated_goal']['functional_fusion']['reobserved']
        b._move_desktop_cursor.assert_called_once()
        assert focus.call_count==2


def test_registered_visual_and_native_nodes_are_one_hypothesis():
    from ui_scene_graph import build_scene_graph
    w,rows,c=fixture()
    box=rows[0]['rect']
    graph=build_scene_graph(app={'hwnd':w['hwnd'],'pid':w['pid']},frame={'registration_id':'r'},
        uia=[rows[0]],visual=[{'role':'textbox','bbox':box,'coordinate_space':'screen_physical','registration_id':'r',
                               'state':{'concept':'message_composer'}}])
    assert len(graph.elements)==1
    assert {e.source for e in graph.elements[0].evidence}=={'UIA','VISION'}
    assert graph.elements[0].to_dict()['action_authorized'] is False
    assert all(not e.verified for e in graph.elements[0].evidence)


def test_visual_hypothesis_cannot_override_native_function_conflict(monkeypatch):
    import desktop_visual_grounding as visual
    import situated_desktop_intent as native
    w,rows,c=fixture(name='Pesquisa',button='Buscar')
    b=NS(_kernel=NS(vision=Mock(),eye=NS(scan_uia_properties=Mock(return_value=rows))))
    b._move_desktop_cursor=Mock(side_effect=AssertionError('no motor'))
    control=c['c0']
    observation={'status':'VISUAL_CANDIDATE','box':control['rect'],'point':control['point'],
                 'role':'text_entry','concept':'message_composer'}
    monkeypatch.setattr(visual,'locate',Mock(return_value=observation))
    monkeypatch.setattr(visual,'revalidate',lambda *a,**k:True)
    monkeypatch.setattr(visual,'bind_native_field',lambda *a:control)
    monkeypatch.setattr(native,'same_geometry',lambda _:True)
    check=Mock(side_effect=AssertionError('conflict must precede action'))
    monkeypatch.setattr(native,'native_control',check)
    method=bridge_method(monkeypatch,'_visual_desktop_target')
    plan={'action':'focus_field','target':'barra de chat','target_role':'text_entry','target_concept':'message_composer','monitor':''}
    out=method(b,w,{'m0':{'rect':w['rect']}},plan,{},NS(check_active=lambda:None,deadline_monotonic=time.monotonic()+60))
    assert out['status']=='TARGET_REQUIRED' and out['situated_stage']=='FUNCTIONAL_CONFLICT'
    b._move_desktop_cursor.assert_not_called();check.assert_not_called()


@pytest.mark.parametrize('change',['none','expired_scan','expired_projection','geometry','cancel_projection'])
def test_functional_reobservation_keeps_history_distinct_from_live_evidence(tmp_path,monkeypatch,change):
    import sqlite3
    from contextlib import closing
    from threading import Event
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,BudgetExhausted
    from pdag_engine import MyelinatedPDAGEngine
    from test_pdag_engine import _record_verified_fixture
    from memory_recall import read_record
    import situated_scene_context as scene
    import situated_desktop_intent as native
    path=tmp_path/'core1_pdag.db'
    key='trajectory:rota teste'
    first=MyelinatedPDAGEngine(str(path),max_nodes=16,dim=16)
    try:
        _record_verified_fixture(first,key,'rota teste')
        historical=read_record(tmp_path,'pdag_nodes',key)
        assert historical['route_provenance']['status']=='OBSERVED'
    finally:first.close()
    second=MyelinatedPDAGEngine(str(path),max_nodes=16,dim=16)
    try:
        w,rows,controls=fixture()
        ctx={'hwnd':w['hwnd'],'pid':w['pid']}
        proposal=second.propose_verified_procedure(key,ctx,expected_intent='rota teste')
        assert proposal and proposal['context_revalidation_required'] and not proposal['execution_authorized']
        assert proposal['route_spec_sha256']==historical['route_provenance']['route_spec_sha256']
        assert proposal['route_version']==historical['route_provenance']['route_version']
        with closing(sqlite3.connect(path)) as conn:before=tuple(conn.iterdump())
        now=[10.]
        valid=[True]
        stop=Event()
        budget=SharedTaskBudget('fixture','BALANCED',time.monotonic()+60,stop,ExecutionLimits(1,0,0,0))
        def scan(*args,**kwargs):
            if change=='expired_scan':now[0]=16.
            return rows
        scanner=Mock(side_effect=scan)
        host=NS(_kernel=NS(eye=NS(scan_uia_properties=scanner),vision=None))
        monkeypatch.setattr(native,'same_geometry',lambda _:valid[0])
        project=scene.native_functional_context
        def projection(*args,**kwargs):
            result=project(*args,**kwargs)
            if change=='expired_projection':now[0]=16.
            if change=='geometry':valid[0]=False
            if change=='cancel_projection':stop.set()
            return result
        monkeypatch.setattr(scene,'native_functional_context',projection)
        if change=='cancel_projection':
            with pytest.raises(BudgetExhausted):
                scene.reobserve_native_function(host,w,controls['c0'],'message_composer',budget,clock=lambda:now[0])
        else:
            live=scene.reobserve_native_function(host,w,controls['c0'],'message_composer',budget,clock=lambda:now[0])
            if change=='none':
                assert live['concept']=='message_composer' and not live['semantic_verified'] and not live['action_authorized']
            else:
                assert live is None
        scanner.assert_called_once_with(w['hwnd'],max_controls=1200,max_depth=24)
        assert read_record(tmp_path,'pdag_nodes',key)['route_provenance']==historical['route_provenance']
        assert budget.snapshot()['inference_calls_used']==0
        with closing(sqlite3.connect(path)) as conn:assert tuple(conn.iterdump())==before
    finally:second.close()
