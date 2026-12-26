import json
import time
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from control_surface_routing import scoped_desktop_request,locate_request,discovery_conflict
from test_kernel_k04d_functional_scene import integrated_bridge,bridge_method
from adaptive_resource_controller import current_task_budget
from test_kernel_k04c_screen_evidence import vision,run
from foveal_readout import screen_evidence,format_readout
from screen_visual_projection import render_sample

def test_named_application_scope_before_service():
    windows=[{'hwnd':7,'pid':8,'started':1.,'app':'Thorium.exe','minimized':False,'owned':False},
             {'hwnd':9,'pid':10,'started':2.,'app':'ChatGPT.exe','minimized':False,'owned':False}]
    b=NS(_kernel=NS(perceptual_present=NS(snapshot=lambda:{'windows':windows,'channels':{'windows':{'status':'OBSERVED'}}})))
    assert scoped_desktop_request(b,'No ChatGPT, posicione seu cursor no campo onde escrevemos mensagens.')['matched_count']==1
    assert scoped_desktop_request(b,'No navegador Thorium, localize o campo de pesquisa.')['locate_only']
    assert scoped_desktop_request(b,'No ChatGPT, não clique no campo') is None
    assert scoped_desktop_request(b,'Abra o ChatGPT') is None

def test_control_reference_is_not_service():
    from browser_task_plan import deliberate
    from test_p0_intent_translation import Bridge,Budget,encoded
    b=Bridge(encoded('access','digital','DeepThink'))
    out=deliberate(b,'ao mandar mensagem o compositor entra em foco, clique em DeepThink',Budget())
    assert out['code']=='CONTROL_NOT_SERVICE' and b._browser_task_plan is None
    assert not out['dispatched']

@pytest.mark.parametrize('action',['locate_control','move_to_control'])
def test_locate_never_moves(monkeypatch,action):
    b,focus,rows=integrated_bridge(monkeypatch,field='Pesquisa',button='Buscar')
    b._budgeted_conversation.side_effect=[NS(text=json.dumps({'action':action,'window':'w0','monitor':'','target':'campo de pesquisa','target_role':'text_entry','target_concept':'search_query'}),finish_reason='stop'),NS(text='{"control":"c0"}',finish_reason='stop')]
    method=bridge_method(monkeypatch,'_translate_desktop_goal')
    token=current_task_budget.set(Mock(deadline_monotonic=time.monotonic()+60))
    try:out=method(b,'No Unseen, localize o campo de pesquisa.',scope_only=True)
    finally:current_task_budget.reset(token)
    b._move_desktop_cursor.assert_not_called()
    assert out['status']==('OBSERVED' if action=='locate_control' else 'TARGET_REQUIRED')
    if action=='locate_control':
        assert out['situated_goal']['expected_effect']=='observe_control_without_input'

def test_monitor_historical_sample_is_not_current_target():
    v=vision();checks=iter([True,True,True,True,False])
    r=run(v,revalidate=lambda:next(checks),preserve_historical=True)
    assert r['status']=='HISTORICAL_SAMPLE' and r['rows']
    assert r['action_authorized'] is False
    assert screen_evidence(r) is None and render_sample(r,(1920,0,3520,900),2) is None
    assert 'quadro anterior' in format_readout('DISPLAY2',r)
    v.capture_screen_region.assert_called_once()

def test_capture_race_still_discards():
    v=vision();checks=iter([True,False])
    r=run(v,revalidate=lambda:next(checks),preserve_historical=True)
    assert r['status']=='TARGET_CHANGED' and not r['rows']
    v.extrair_texto_e_coordenadas.assert_not_called()


def test_object_label_does_not_override_explicit_internal_browser_scope():
    b=NS(_kernel=NS(perceptual_present=NS(snapshot=lambda:{'windows':[{'hwnd':7,'pid':8,'started':1.,'app':'ChatGPT.exe','minimized':False,'owned':False}], 'channels':{'windows':{'status':'OBSERVED'}}})))
    assert scoped_desktop_request(b,'No navegador interno, clique em ChatGPT') is None

@pytest.mark.parametrize('action',['focus_field','interact_control'])
def test_scoped_positioning_does_not_authorize_focus(monkeypatch,action):
    b,focus,rows=integrated_bridge(monkeypatch)
    b._budgeted_conversation.side_effect=[NS(text=json.dumps({'action':action,'window':'w0','monitor':'','target':'barra de chat','target_role':'text_entry','target_concept':'message_composer'}),finish_reason='stop')]
    method=bridge_method(monkeypatch,'_translate_desktop_goal')
    token=current_task_budget.set(Mock(deadline_monotonic=time.monotonic()+60))
    try:out=method(b,'No Unseen, posicione seu cursor na barra de chat.',scope_only=True)
    finally:current_task_budget.reset(token)
    assert out['code']=='SCOPED_CONTROL_UNRESOLVED'
    b._move_desktop_cursor.assert_not_called();focus.assert_not_called()
