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

def test_kernel_typed_function_rejects_unrelated_edit_before_focus(monkeypatch):
    import json
    from adaptive_resource_controller import current_task_budget
    from test_p59_situated_desktop_intent import integrated_bridge
    b,focus=integrated_bridge(monkeypatch)
    b._kernel.eye.scan_uia_properties.return_value[0]['name']='Pesquisa'
    b._budgeted_conversation.side_effect=[NS(text=json.dumps({'action':'focus_field','window':'w0','monitor':'m0',
        'target':'barra de chat','target_role':'text_entry','target_concept':'message_composer'}),finish_reason='stop')]
    b._visual_desktop_target=Mock(return_value={'status':'TARGET_REQUIRED','reply':'no confirmed target'})
    token=current_task_budget.set(Mock(deadline_monotonic=time.monotonic()+60))
    try:out=b._translate_desktop_goal('No ChatGPT clique na barra de chat')
    finally:current_task_budget.reset(token)
    assert out['status']=='TARGET_REQUIRED'
    b._move_desktop_cursor.assert_not_called();focus.assert_not_called()
    known=b._visual_desktop_target.call_args.kwargs['known_functions']
    assert next(iter(known.values()))['concept']=='search_query'
