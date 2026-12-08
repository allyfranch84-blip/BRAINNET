import os
import time
from threading import Event
from unittest.mock import Mock
from types import SimpleNamespace as NS
import pytest
from PIL import Image
from execution_authority import authorization_scope
from conversation_router import local_conversation
from operational_self import operational_state,model_context
from screen_visual_projection import reconstruct_frame
from shell_selection import candidate,select_observed_option
import shell_selection as shell

def test_identity_no_forced_persona():
    r=local_conversation('Quem é você?',model_settings={'model':'qwen2.5:7b','automatic':True})
    assert 'qwen2.5:7b' in r['reply'] and 'integrado' in r['reply'] and 'seleção automática' in r['reply']
    assert 'Sou a BRAINNET' not in r['reply']

def test_explicit_media_limits_in_projection():
    from test_kernel_k04e_self_model import bridge
    b=bridge();s=operational_state(b,'qwen2.5:7b')
    assert s['capabilities']['video_comprehension']['status']=='NO_GENERAL_ADAPTER'
    assert s['capabilities']['visual_imagination']['status']=='AVAILABLE_TO_REQUEST'
    assert 'cada capacidade específica' in model_context(b,'qwen2.5:7b')

def test_visual_actual_frame_to_local_model():
    frame=Image.new('RGB',(1600,900),'red')
    vision=Mock()
    vision._consultar_visual_json.return_value={'explanation':'discarded','visual':{'type':'scene','title':'discarded',
          'shapes':[{'kind':'rect','x':20,'y':20,'width':900,'height':500,'color':'red'}]}}
    budget=Mock(deadline_monotonic=time.monotonic()+60)
    r=reconstruct_frame(vision,frame,budget,endpoint='http://127.0.0.1:11435/api/chat')
    assert r['status']=='VISUAL_HYPOTHESIS' and not r['pixel_fidelity_verified'] and not r['action_authorized']
    image=vision._consultar_visual_json.call_args.args[0]
    assert image.size==(960,540) and image.getpixel((0,0))==(255,0,0)
    assert 'discarded' not in str(r)
    budget.reserve.assert_called_once_with('visual')
    budget.begin_inference.assert_called_once()

@pytest.mark.parametrize('endpoint',['https://example.org/api/chat','http://127.0.0.1@example.org/api/chat'])
def test_remote_visual_endpoint_refused(endpoint):
    vision=Mock()
    assert reconstruct_frame(vision,Image.new('RGB',(20,20)),Mock(),endpoint=endpoint)['status']=='LOCAL_ENDPOINT_REQUIRED'
    vision._consultar_visual_json.assert_not_called()

def test_visual_private_text_primitive_rejected():
    vision=Mock()
    vision._consultar_visual_json.return_value={'explanation':'x','visual':{'type':'scene','title':'x','shapes':[{'kind':'text','x':10,'y':10,'label':'private','color':'ink','size':14}]}}
    assert reconstruct_frame(vision,Image.new('RGB',(20,20)),Mock(deadline_monotonic=time.monotonic()+60),endpoint='http://localhost:11435/api/chat')['status']=='INVALID_DRAFT'

def test_frame_callback_only_after_valid_capture():
    from test_kernel_k04c_screen_evidence import vision,run
    v=vision();callback=Mock();run(v,on_frame=callback)
    callback.assert_called_once_with(v.capture_screen_region.return_value)
    callback.reset_mock();checks=iter([True,False])
    run(v,on_frame=callback,revalidate=lambda:next(checks))
    callback.assert_not_called()

def rows(current='AUTO',label='Reasoning high'):
    return [{'id':'effort-mode','value':current,'disabled':True,'options':[{'value':'AUTO','label':'Auto'},{'value':'DEEP','label':label}]}]

def test_selection_registry_not_label_specific():
    assert candidate(rows(),'Reasoning high')==('effort-mode','AUTO','DEEP',True)
    assert candidate(rows()+rows(),'Reasoning high') is None
    assert candidate(rows(),'DeepThink') is None
    assert candidate([{'id':'arbitrary','value':'AUTO','disabled':False,'options':[{'value':'DEEP','label':'Reasoning high'}]}],'Reasoning high') is None

def fixture(monkeypatch,current='AUTO'):
    binding={'hwnd':7,'pid':os.getpid(),'number':1,'rect':(0,0,800,600)}
    monkeypatch.setattr(shell,'read_foreground_display',lambda:binding)
    b=NS(_window=NS(evaluate_js=Mock(return_value=rows(current))),
         get_effort_mode=Mock(return_value={'ok':True,'mode':current}),
         set_effort_mode=Mock(return_value={'ok':True,'mode':'DEEP'}))
    return b,Mock()

def test_already_selected_no_effect(monkeypatch):
    b,budget=fixture(monkeypatch,'DEEP')
    result=select_observed_option(b,'Clique em Reasoning high',budget)
    assert result['own_selection']['status']=='ALREADY_SELECTED' and not result['dispatched']
    b.set_effort_mode.assert_not_called()

def test_registered_controller_effect_readback(monkeypatch):
    b,budget=fixture(monkeypatch)
    b.get_effort_mode.side_effect=[{'ok':True,'mode':'AUTO'},{'ok':True,'mode':'DEEP'}]
    with authorization_scope(Event()):
        result=select_observed_option(b,'Clique em Reasoning high',budget)
    assert result['status']=='EFFECT_VERIFIED' and result['dispatched'] and not result['own_selection']['physical_click']
    b.set_effort_mode.assert_called_once_with('DEEP')
    assert b._window.evaluate_js.call_count==2

def test_no_authority_or_compound_request(monkeypatch):
    b,budget=fixture(monkeypatch)
    with pytest.raises(PermissionError):select_observed_option(b,'Clique em Reasoning high',budget)
    assert select_observed_option(b,'Você consegue? se sim clique em Reasoning high',budget) is None
    b.set_effort_mode.assert_not_called()

def test_ui_backend_disagreement_no_write(monkeypatch):
    b,budget=fixture(monkeypatch)
    b.get_effort_mode.return_value={'ok':True,'mode':'FAST'}
    with authorization_scope(Event()):
        assert select_observed_option(b,'Clique em Reasoning high',budget)['status']=='TARGET_CHANGED'
    b.set_effort_mode.assert_not_called()


def test_failed_controller_readback_is_attempt_not_no_dispatch(monkeypatch):
    b,budget=fixture(monkeypatch)
    b.get_effort_mode.side_effect=[{'ok':True,'mode':'AUTO'},{'ok':True,'mode':'AUTO'}]
    with authorization_scope(Event()):
        result=select_observed_option(b,'Clique em Reasoning high',budget)
    assert result['status']=='GOAL_UNVERIFIED' and result['dispatched']
    assert not result['own_selection']['state_verified']
    b.set_effort_mode.assert_called_once()
