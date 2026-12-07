"""Native foreground binding and own-shell focus contracts; no real Win32 calls."""
import sys
import os
import threading
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
import perceptual_present as present
import shell_composer_focus as focus
from execution_authority import authorization_scope
from test_kernel_k04_surface_routing import bridge_methods,make_bridge,snapshot

BIND={'hwnd':7,'pid':os.getpid(),'device':'DISPLAY2','number':2,'rect':(800,0,1600,600)}

def native_fixture(monkeypatch):
    gui=NS(GetForegroundWindow=Mock(return_value=7),IsWindow=Mock(return_value=True),IsIconic=Mock(return_value=False))
    proc=NS(GetWindowThreadProcessId=Mock(return_value=(3,os.getpid())))
    api=NS(MonitorFromWindow=Mock(return_value=4),GetMonitorInfo=Mock(return_value={'Device':'DISPLAY2'}),
           EnumDisplaySettingsEx=Mock(return_value=NS(Position_x=800,Position_y=0,PelsWidth=800,PelsHeight=600)))
    for name,m in [('win32gui',gui),('win32process',proc),('win32api',api)]:monkeypatch.setitem(sys.modules,name,m)
    return gui,api,proc

def test_native_monitor_binding(monkeypatch):
    gui,api,proc=native_fixture(monkeypatch)
    assert present.read_foreground_display()==BIND
    assert api.MonitorFromWindow.call_args.args==(7,0)

@pytest.mark.parametrize('change',['foreground','monitor','minimized','missing'])
def test_native_binding_rejects_race(monkeypatch,change):
    gui,api,proc=native_fixture(monkeypatch)
    if change=='foreground':gui.GetForegroundWindow.side_effect=[7,9]
    if change=='monitor':api.MonitorFromWindow.side_effect=[4,5]
    if change=='minimized':gui.IsIconic.side_effect=[False,True]
    if change=='missing':api.MonitorFromWindow.return_value=0
    assert present.read_foreground_display() is None

def test_ambiguous_snapshot_uses_native_foreground_binding(monkeypatch):
    monkeypatch.setattr(present,'read_foreground_display',lambda:BIND)
    ns,shell=bridge_methods()
    b=make_bridge(snapshot(rect=(700,0,900,500)))
    result=ns['_read_situated_interface'](b,'O que está na tela?')
    assert result['observed_monitor']==2
    b._read_visible_content.assert_called_once_with(number=2,foreground_binding=BIND)

def test_explicit_browser_never_native_fallback(monkeypatch):
    reader=Mock(return_value=BIND);monkeypatch.setattr(present,'read_foreground_display',reader)
    ns,shell=bridge_methods();b=make_bridge(snapshot())
    assert ns['_read_situated_interface'](b,'O que está no navegador interno?')['status']=='TARGET_REQUIRED'
    reader.assert_not_called()

def own_fixture(monkeypatch):
    b=NS(_window=NS(evaluate_js=Mock(return_value='{"status":"FOCUS_OBSERVED"}')))
    budget=NS(check_active=Mock())
    monkeypatch.setattr(focus,'read_foreground_display',Mock(return_value=BIND))
    return b,budget

@pytest.mark.parametrize('status',['FOCUS_OBSERVED','ALREADY_FOCUSED'])
def test_own_composer_focus_verified(monkeypatch,status):
    b,budget=own_fixture(monkeypatch)
    b._window.evaluate_js.return_value={'status':status}
    with authorization_scope(threading.Event()):
        result=focus.focus_own_composer(b,budget)
    assert result['status']=='EFFECT_VERIFIED'
    assert result['surface_observation']['focus_verified']
    assert not result['dispatched']
    b._window.evaluate_js.assert_called_once_with(focus.FOCUS_SCRIPT)

def test_no_authority_no_dom_effect(monkeypatch):
    b,budget=own_fixture(monkeypatch)
    with pytest.raises(PermissionError):focus.focus_own_composer(b,budget)
    b._window.evaluate_js.assert_not_called()

def test_external_window_not_substituted(monkeypatch):
    b,budget=own_fixture(monkeypatch)
    monkeypatch.setattr(focus,'read_foreground_display',lambda:{**BIND,'pid':os.getpid()+1})
    with authorization_scope(threading.Event()):
        assert focus.focus_own_composer(b,budget) is None
    b._window.evaluate_js.assert_not_called()

def test_focus_unconfirmed_not_repeated(monkeypatch):
    b,budget=own_fixture(monkeypatch)
    b._window.evaluate_js.return_value={'status':'FOCUS_UNCONFIRMED'}
    with authorization_scope(threading.Event()):
        assert focus.focus_own_composer(b,budget)['status']=='TARGET_REQUIRED'
    b._window.evaluate_js.assert_called_once()

def test_native_context_changes_after_effect(monkeypatch):
    b,budget=own_fixture(monkeypatch)
    monkeypatch.setattr(focus,'read_foreground_display',Mock(side_effect=[BIND,BIND,{**BIND,'hwnd':8}]))
    with authorization_scope(threading.Event()):
        assert focus.focus_own_composer(b,budget)['status']=='TARGET_CHANGED'
    b._window.evaluate_js.assert_called_once()

def test_kernel_routes_functional_request_to_own_focus(monkeypatch):
    import adaptive_resource_controller
    ns,shell=bridge_methods();b=make_bridge(snapshot())
    effect=Mock(return_value={'status':'EFFECT_VERIFIED','reply':'focus fixture'})
    monkeypatch.setattr(focus,'focus_own_composer',effect)
    token=adaptive_resource_controller.current_task_budget.set(NS())
    try:
        out=ns['_describe_unbound_field_surface'](b,'Clique no campo onde escrevo mensagens.')
        assert out['status']=='EFFECT_VERIFIED'
        effect.assert_called_once()
        assert ns['_describe_unbound_field_surface'](b,'Clique no campo de pesquisa.')['status']=='TARGET_REQUIRED'
        assert effect.call_count==1
    finally:adaptive_resource_controller.current_task_budget.reset(token)

def test_script_never_writes_or_sends():
    s=focus.FOCUS_SCRIPT
    assert 'document.elementFromPoint' in s and 'document.activeElement===input' in s
    assert 'input.focus(' in s and 'candidates.length!==1' in s
    for forbidden in ('input.value','click()','dispatchEvent','execCommand','submit()'):
        assert forbidden not in s
