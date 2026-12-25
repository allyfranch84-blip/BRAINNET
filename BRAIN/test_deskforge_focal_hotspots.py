"""Current-frame/ROI and verified hotspot contracts. No physical action or model calls."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import time
from PIL import Image
import pytest
import desktop_visual_grounding as v
from ui_concept_schemas import UIConceptSchemas,signature
from visual_attention import VisualAttentionManager
from test_deskforge_integration import WINDOW,MONITORS,PLAN,capture,budget

def study(memory,*,scope=WINDOW):
    obs={'source':'LOCAL_DESKFORGE_POINT','pixel_stability_verified':True,
         'concept':'message_composer','features':signature(capture(scope['rect'])),
         'roi':scope['rect'],'point':(-600,450)}
    native={'rect':(-900,300,-300,600)}
    assert not memory.learn_verified_hotspot(scope,'unverified',obs,native)
    for i in range(3):
        assert memory.learn_verified_hotspot(scope,'independent_'+str(i),obs,native,function_verified=True)
    assert not memory.learn_verified_hotspot(scope,'independent_0',obs,native,function_verified=True)
    return obs,native

def test_only_verified_native_support_and_fhrr_persists(tmp_path):
    path=tmp_path/'schema.json';m=UIConceptSchemas(path)
    obs,native=study(m)
    m=UIConceptSchemas(path)
    assert m.summary()['verified_hotspots']==3
    assert m.has_verified_hotspots(WINDOW,'message_composer')
    assert not m.has_verified_hotspots({**WINDOW,'app':'another.exe'},'message_composer')
    hint=m.predict_verified_hotspot(WINDOW,obs['features'],'message_composer')
    assert hint['support']==3 and not hint['action_authorized']
    data=path.read_text()
    assert WINDOW['app'] not in data and 'independent_' not in data
    for _ in range(3):assert m.predict_verified_hotspot(WINDOW,obs['features'],'message_composer')
    assert m.predict_verified_hotspot(WINDOW,obs['features'],'message_composer') is None

def test_memory_hit_skips_server_only_after_fresh_native_verification():
    m=UIConceptSchemas();study(m)
    sup=Mock();query=Mock(side_effect=AssertionError('must not call model'))
    reobserve=Mock(return_value=True)
    attention=Mock()
    r=v.locate_deskforge(WINDOW,MONITORS,PLAN,budget(),capture=capture,owner=lambda *_:True,
        valid=lambda _:True,query=query,memory_check=lambda:4*1024**3,supervisor=sup,
        memory=m,verify_hotspot=reobserve,attention=attention)
    assert r['source']=='LOCAL_HOTSPOT_REOBSERVED' and r['status']=='VISUAL_CANDIDATE'
    assert r['attention_support']==3 and not r['semantic_verified']
    sup.ensure_deskforge.assert_not_called();query.assert_not_called()
    reobserve.assert_called_once();attention.note_specialist_focus.assert_called_once()

def test_stale_or_refuted_hotspot_falls_back_to_deskforge():
    m=UIConceptSchemas();study(m)
    sup=Mock();sup.ensure_deskforge.return_value='READY'
    query=Mock(return_value=('pyautogui.click(0.5000, 0.5000)',{}))
    r=v.locate_deskforge(WINDOW,MONITORS,PLAN,budget(),capture=capture,owner=lambda *_:True,
        valid=lambda _:True,query=query,memory_check=lambda:4*1024**3,supervisor=sup,
        memory=m,verify_hotspot=lambda _:False)
    assert r['source']=='LOCAL_DESKFORGE_POINT' and r['status']=='VISUAL_CANDIDATE'
    query.assert_called_once();sup.ensure_deskforge.assert_called_once()
    assert r['features']==signature(capture(WINDOW['rect']))

def test_unverified_point_does_not_enter_hotspot_memory():
    m=UIConceptSchemas()
    obs={'source':'LOCAL_DESKFORGE_POINT','pixel_stability_verified':True,'concept':'message_composer',
         'features':signature(capture(WINDOW['rect'])),'roi':WINDOW['rect'],'point':(-600,450)}
    assert not m.learn_verified_hotspot(WINDOW,'wrong',obs,{'rect':(-100,0,-1,100)},function_verified=True)
    assert not m.learn_verified_hotspot(WINDOW,'wrong',{**obs,'source':'LOCAL_VLM_WINDOW_ROI'},
        {'rect':(-900,300,-300,600)},function_verified=True)
    assert m.summary()['verified_hotspots']==0

@pytest.fixture
def preview_case(monkeypatch):
    monkeypatch.setenv('BRAINNET_DESKFORGE','1')
    supervisor=Mock();supervisor.ensure_deskforge.return_value='READY'
    kernel=SimpleNamespace(deskforge_supervisor=supervisor)
    preview=Mock()
    preview.current.return_value=True
    preview.describe.return_value={'ok':True}
    preview.pixels.return_value=Image.new('RGB',(480,270))
    preview.pin_specialist.return_value=True
    ctx={'key':'secret','seq':6,'revision':4}
    data={'display':{'left':-1600,'top':0,'width':1600,'height':900},
          'regiao':{'box':[.25,.25,.75,.75]},'foco':{'x':.8,'y':.1}}
    return kernel,preview,ctx,data

def test_readonly_preview_tunnel_and_exact_frame_mapping(preview_case):
    kernel,p,ctx,data=preview_case
    query=Mock(return_value=('pyautogui.click(0.2500, 0.5000)',{'completion_tokens':12}))
    result=v.preview_deskforge(kernel,p,ctx,data,'botão',budget(),query=query,memory_check=lambda:4*1024**3)
    assert result['status']=='VISUAL_CANDIDATE' and result['point']==(-1000,450)
    assert result['attention_mode']=='SELECTED_TUNNEL' and not result['dispatched']
    p.pixels.assert_called_once_with('secret',6,4,target=[.25,.25,.75,.75])
    p.pin_specialist.assert_called_once_with('secret',6,4,(-1000,450))
    assert query.call_args.args[1]=={'target_role':'other','target':'botão'}

def test_deictic_target_uses_existing_live_interest_not_whole_monitor(preview_case):
    kernel,p,ctx,data=preview_case
    data['regiao']=None
    query=Mock(return_value=('pyautogui.click(0.5000, 0.5000)',{}))
    r=v.preview_deskforge(kernel,p,ctx,data,'este botão',budget(),query=query,memory_check=lambda:4*1024**3)
    assert r['attention_mode']=='PERIPHERAL_POINT_OF_INTEREST'
    roi=p.pixels.call_args.kwargs['target']
    assert roi[0]>.5 and roi[3]<.5

def test_stale_preview_does_not_send_image_or_show_marker(preview_case):
    kernel,p,ctx,data=preview_case
    p.current.side_effect=[True,False]
    query=Mock()
    r=v.preview_deskforge(kernel,p,ctx,data,'botão',budget(),query=query,memory_check=lambda:4*1024**3)
    assert r['status']=='STALE_FRAME';query.assert_not_called();p.pin_specialist.assert_not_called()

def test_no_background_query_and_exact_overlay_removed_on_change():
    attention=VisualAttentionManager(None)
    p=attention.preview
    p.session='key';p.revision=3;p.until=time.monotonic()+10
    data={'display':{'left':0,'top':0,'width':100,'height':100}}
    p.evidence[1]=(time.monotonic(),3,data)
    p._images[1]='fixture_encoded'
    p.latest={'status':'FRAME','revision':3,'image':'fixture_encoded'}
    assert p.pin_specialist('key',1,3,(30,40))
    row=dict(p.latest)
    p._specialist_overlay(row)
    assert row['focus']=={'x':.3,'y':.4,'reason':'deskforge'}
    row={'status':'FRAME','revision':3,'image':'changed'}
    p._specialist_overlay(row)
    assert 'focus' not in row and p._specialist_focus is None
    assert p.pin_specialist('key',1,3,(30,40))
    p.stop()
    assert p._specialist_focus is None

def test_preview_question_routes_specialist_without_generic_conversation(monkeypatch,preview_case):
    kernel,p,ctx,data=preview_case
    p.describe.return_value=data
    kernel.visual_attention=SimpleNamespace(preview=p)
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_vision_chat')
    ns={};exec(compile(ast.Module(body=[method],type_ignores=[]),'BRAINNET.py','exec'),ns)
    call=Mock(return_value={'status':'VISUAL_CANDIDATE','dispatched':False})
    monkeypatch.setattr(v,'preview_deskforge',call)
    bridge=SimpleNamespace(_kernel=kernel,_budgeted_conversation=Mock())
    r=ns['_vision_chat'](bridge,'Localize o botão iniciar',ctx)
    assert r['status']=='VISUAL_CANDIDATE'
    assert call.call_args.args[4]=='o botão iniciar'
    bridge._budgeted_conversation.assert_not_called()

def test_continuous_sensor_samples_focal_roi_from_existing_capture():
    from visual_continuity import ContinuousVision
    observer=ContinuousVision()
    cap=Mock(side_effect=lambda _:Image.new('RGB',(100,100),'white'))
    observer.start(rect=(0,0,100,100),capture=cap,valid=lambda:True,
        seconds=2,fps=10,authorized=True)
    try:
        deadline=time.monotonic()+1
        assert observer.note_focus((20,20,30,30))
        assert not observer.note_focus((-10,0,5,5))  # outside active monitor
        while time.monotonic()<deadline and 'focal' not in observer.snapshot():time.sleep(.01)
        state=observer.snapshot()
        assert state['focal']['source']=='DESKFORGE_ATTENTION_HINT'
        assert state['focal']['status'] in ('BASELINE','STABLE')
        assert cap.call_count>=state['frames'] and state['llm_calls']==0
        assert all(c.args==((0,0,100,100),) for c in cap.call_args_list)
    finally:observer.close()
    assert 'focal' not in observer.snapshot()

def test_schema_store_path_survives_ephemeral_localappdata(tmp_path,monkeypatch):
    stable=tmp_path/'stable'/'ui_concept_schemas_v1.json'
    monkeypatch.setenv('BRAINNET_UI_CONCEPT_SCHEMA_PATH',str(stable))
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path/'temp1'))
    study(UIConceptSchemas.local())
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path/'temp2'))
    assert UIConceptSchemas.local().summary()['verified_hotspots']==3


def manual_case(monkeypatch):
    import execution_authority
    monkeypatch.setenv('BRAINNET_DESKFORGE','1')
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda *_:None)
    sup=Mock();sup.ensure_deskforge.return_value='READY'
    sup.deskforge_snapshot.return_value={'state':'READY','endpoint':'http://127.0.0.1:8080','reason':None}
    display={'number':2,'left':-1600,'top':0,'width':1600,'height':900}
    bridge=SimpleNamespace(_kernel=SimpleNamespace(deskforge_supervisor=sup),_active_workspace_chat='chat')
    bridge._move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED','reply':'Cursor próprio deslocado.',
        'goal_verified':True,'own_cursor':{'after':(-800,450),'window_position_verified':True,'physical_input_dispatched':False}})
    cap=Mock(side_effect=lambda rect:Image.new('RGB',(rect[2]-rect[0],rect[3]-rect[1]),'white'))
    query=Mock(return_value=('pyautogui.click(0.5000, 0.5000)',{'completion_tokens':12}))
    kw=dict(displays=lambda:[display],capture=cap,query=query,memory_check=lambda:4*1024**3)
    return bridge,sup,display,cap,query,kw


def test_manual_start_does_not_capture_or_infer(monkeypatch):
    b,s,d,c,q,kw=manual_case(monkeypatch)
    r=v.manual_deskforge_command(b,'/deskforge iniciar',budget(),'chat',**kw)
    assert r['status']=='READY' and r['operational_route']=='DESKFORGE_MANUAL'
    s.ensure_deskforge.assert_called_once()
    c.assert_not_called();q.assert_not_called();b._move_desktop_cursor.assert_not_called()


def test_manual_grounding_uses_exact_monitor_and_does_not_move(monkeypatch):
    b,s,d,c,q,kw=manual_case(monkeypatch)
    r=v.manual_deskforge_command(b,'/deskforge localizar monitor 2 :: botão Iniciar',budget(),'chat',**kw)
    assert r['status']=='VISUAL_CANDIDATE' and r['point']==(-800,450)
    assert r['point_monitor_fraction']==(.5,.5) and r['pixel_stability_verified']
    assert not r['semantic_verified'] and not r['dispatched']
    assert c.call_args_list[0].args[0]==(-1600,0,0,900)
    assert q.call_count==1 and r['actual_model']==v.DESKFORGE_MODEL
    b._move_desktop_cursor.assert_not_called()


def test_manual_move_reobserves_patch_and_uses_only_owned_marker(monkeypatch):
    b,s,d,c,q,kw=manual_case(monkeypatch)
    r=v.manual_deskforge_command(b,'/deskforge mover monitor 2 :: botão Iniciar',budget(),'chat',**kw)
    assert r['status']=='CURSOR_POSITION_VERIFIED' and r['goal_verified']
    assert not r['semantic_verified'] and not r['dispatched']
    assert r['own_cursor']['physical_input_dispatched'] is False
    assert c.call_count==2 and c.call_args_list[1].args[0]==(-820,430,-779,471)
    b._move_desktop_cursor.assert_called_once_with('point',(-800,450))


def test_manual_move_refuses_changed_local_pixels(monkeypatch):
    b,s,d,c,q,kw=manual_case(monkeypatch)
    c.side_effect=lambda rect:Image.new('RGB',(rect[2]-rect[0],rect[3]-rect[1]),
        'white' if rect[2]-rect[0]==1600 else 'black')
    r=v.manual_deskforge_command(b,'/deskforge mover monitor 2 :: botão',budget(),'chat',**kw)
    assert r['status']=='TARGET_CHANGED' and not r['pixel_stability_verified']
    b._move_desktop_cursor.assert_not_called()


def test_manual_move_refuses_invalid_model_output_and_unknown_monitor(monkeypatch):
    b,s,d,c,q,kw=manual_case(monkeypatch)
    q.return_value=('pyautogui.click(200,800)',{})
    r=v.manual_deskforge_command(b,'/deskforge mover monitor 2 :: botão',budget(),'chat',**kw)
    assert r['status']=='VISUAL_TARGET_UNCONFIRMED'
    b._move_desktop_cursor.assert_not_called()
    c.reset_mock();q.reset_mock()
    r=v.manual_deskforge_command(b,'/deskforge mover monitor 1 :: botão',budget(),'chat',**kw)
    assert r['status']=='TARGET_REQUIRED'
    c.assert_not_called();q.assert_not_called()


def test_manual_move_does_not_claim_target_identity_or_position_if_marker_failed(monkeypatch):
    b,s,d,c,q,kw=manual_case(monkeypatch)
    b._move_desktop_cursor.return_value={'reply':'Não confirmei.','goal_verified':False,'own_cursor':{}}
    r=v.manual_deskforge_command(b,'/deskforge mover monitor 2 :: botão',budget(),'chat',**kw)
    assert r['status']=='CURSOR_POSITION_UNCONFIRMED' and not r['goal_verified'] and not r['semantic_verified']


def test_manual_move_aborts_when_chat_changes_during_inference(monkeypatch):
    b,s,d,c,q,kw=manual_case(monkeypatch)
    def infer(*args):
        b._active_workspace_chat='other'
        return 'pyautogui.click(0.5000, 0.5000)',{}
    q.side_effect=infer
    r=v.manual_deskforge_command(b,'/deskforge mover monitor 2 :: botão',budget(),'chat',**kw)
    assert r['status']=='STALE_FRAME'
    b._move_desktop_cursor.assert_not_called()


def test_main_manual_command_before_generic_interpretation():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_send_command_observed')
    src=ast.unparse(method)
    assert src.index('manual_deskforge_command(self, text')<src.index('result = deliberate(self, text,')


def test_manual_point_native_evidence_is_independent_and_no_input(monkeypatch):
    b,s,d,c,q,kw=manual_case(monkeypatch)
    inspector=Mock(return_value={'status':'NATIVE_ROLE_OBSERVED','roles':['campo de escrita']})
    r=v.manual_deskforge_command(b,'/deskforge localizar monitor 2 :: botão enviar',budget(),'chat',point_inspector=inspector,**kw)
    assert r['native_point_evidence']['roles']==['campo de escrita']
    assert 'campo de escrita' in r['reply'] and 'Função efetiva não testada' in r['reply']
    assert not r['semantic_verified'] and not r['dispatched'] and r['semantic_learning_blocked']
    inspector.assert_called_once_with(b._kernel,d,(-800,450))
    b._move_desktop_cursor.assert_not_called()


def test_native_point_checks_bounds_and_not_target_text():
    from visual_attention import chat_control_map
    display={'left':-100,'top':0,'width':100,'height':100}
    rows=[{'rect':(-90,10,-40,50),'control_type':'EditControl','is_offscreen':False,
           'is_password':False,'keyboard_focusable':True,'is_enabled':True,'name':'Prompt','automation_id':'prompt-textarea'},
          {'rect':(-35,30,-10,50),'control_type':'ButtonControl','is_offscreen':False,
           'is_password':False,'is_enabled':True,'name':'Enviar'}]
    assert [r['role'] for r in chat_control_map(rows,display,(0,0,1,1),physical_point=(-50,45))]==['campo de escrita']
    assert [r['role'] for r in chat_control_map(rows,display,(0,0,1,1),physical_point=(-20,45))]==['enviar']
    assert chat_control_map(rows,display,(0,0,1,1),physical_point=(-40,45))==[]
