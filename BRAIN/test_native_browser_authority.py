"""Native authority boundary: synthetic events and mocked host; no actual UI/input."""
import threading
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest

from execution_authority import authorization_scope
from native_browser_authority import (
    capture_native_authority, native_authority_live, needs_native_authority,
)


@pytest.mark.parametrize('mode', ['cursor_move', 'marker_clear', 'marker', 'search_submit',
    'field_write', 'field_submit', 'field_enter', 'unknown', None, [], {}])
def test_effect_and_unknown_modes_require_authority(mode):
    assert needs_native_authority('local_motor_start', {'mode': mode, 'authorized': True})


@pytest.mark.parametrize('mode', ['dialogue_probe', 'link_probe', 'search_probe', 'viewport',
    'field_probe', 'field_hit', 'field_active', 'field_verify', 'field_submit_verify', 'link_hit'])
def test_read_modes_do_not_need_effect_authority(mode):
    assert not needs_native_authority('local_motor_start', {'mode': mode})


@pytest.mark.parametrize('action', ['show', 'status', 'navigate', 'pointer_job_poll', 'local_motor_poll'])
def test_manual_and_observation_contract_unchanged(action):
    assert not needs_native_authority(action, {})


def test_payload_flag_and_cancel_event_are_not_authority():
    assert needs_native_authority('pointer_job_start', {'cancel_event': threading.Event(), 'authorized': True})
    with pytest.raises(PermissionError):
        capture_native_authority()
    assert not native_authority_live(True)


def test_capture_existing_token_and_revoke_across_thread():
    token = threading.Event()
    with authorization_scope(token):
        captured = capture_native_authority()
    assert captured is token
    seen = []
    worker = threading.Thread(target=lambda: seen.append(native_authority_live(captured)))
    worker.start(); worker.join()
    token.set()
    worker = threading.Thread(target=lambda: seen.append(native_authority_live(captured)))
    worker.start(); worker.join()
    assert seen == [True, False]
    with authorization_scope(token), pytest.raises(PermissionError):
        capture_native_authority()


def test_revoked_pointer_timer_stops_without_new_dispatch():
    from browser_pointer_gesture import PointerJob
    job = object.__new__(PointerJob)
    job.command_authority = threading.Event()
    job.command_authority.set()
    job.cancel = threading.Event()
    job.core = Mock()
    job.finish = Mock()
    job.tick()
    job.finish.assert_called_once_with('TARGET_CHANGED_OR_CANCELLED')
    job.core.ExecuteScriptAsync.assert_not_called()
    job.core.CallDevToolsProtocolMethodAsync.assert_not_called()


def test_ui_entry_refuses_effect_without_captured_authority():
    from embedded_browser import EmbeddedBrowser
    host = object.__new__(EmbeddedBrowser)
    for action, data in [('pointer_job_start', {'cancel_event': threading.Event()}),
                         ('local_motor_start', {'mode': 'field_write', 'authorized': True})]:
        assert host._on_ui(None, action, 'fixture', data) == {'ok': False, 'status': 'AUTHORIZATION_REQUIRED'}
        token = threading.Event(); token.set()
        assert host._on_ui(None, action, 'fixture', data, command_authority=token) == {'ok': False, 'status': 'AUTHORIZATION_REQUIRED'}


@pytest.mark.parametrize('kind',['cancel','deadline','invalid'])
def test_fusion_task_limits_cannot_start_observation(kind):
    import time
    from embedded_browser import EmbeddedBrowser
    host=object.__new__(EmbeddedBrowser)
    host._observe=Mock()
    cancel=threading.Event()
    if kind=='cancel':cancel.set()
    payload={'authorized':True,'task_cancel':None if kind=='invalid' else cancel,
             'task_deadline':time.monotonic()+(-1 if kind=='deadline' else 60)}
    with pytest.raises(ValueError):
        host._start_fusion('fixture',{},payload)
    host._observe.assert_not_called()


def test_fusion_timer_revoked_before_capture_discards_task(monkeypatch):
    import sys
    import time
    import embedded_browser as browser
    class Tick:
        def __iadd__(self,fn):
            self.fn=fn
            return self
    class Timer:
        def __init__(self):
            self.Tick=Tick()
            self.Stop=Mock()
            self.Dispose=Mock()
            timers.append(self)
        def Start(self):pass
    timers=[]
    monkeypatch.setitem(sys.modules,'System.Windows.Forms',NS(Timer=Timer))
    monkeypatch.setattr(browser,'allowed_navigation',lambda url:True)
    monkeypatch.setattr(browser,'same_capture_context',lambda **kw:True)
    host=object.__new__(browser.EmbeddedBrowser)
    host._capture_job=host._fusion_job=None
    host.ocr_provider=Mock()
    host._observe=Mock()
    host._capture_viewport=Mock()
    host.active='fixture'
    core=NS(Source='https://example.org/',ExecuteScriptAsync=Mock(return_value=Mock()))
    row={'control':NS(CoreWebView2=core,ClientSize=NS(Width=100,Height=100)),
         'generation':1}
    host.tabs={'fixture':row}
    cancel=threading.Event()
    host._start_fusion('fixture',row,{'authorized':True,'task_cancel':cancel,
                                      'task_deadline':time.monotonic()+60})
    cancel.set()
    timers[0].Tick.fn()
    assert row['fusion']=={'status':'CANCELLED'}
    assert row['visual_capture'] is None and host._fusion_job is None
    host._capture_viewport.assert_not_called()
    host.ocr_provider.assert_not_called()
    timers[0].Dispose.assert_called_once()


def test_dom_recovery_forwards_existing_task_limits():
    import time
    from browser_context_read import read_active_browser
    context={'ok':True,'scope':'INTERNAL_BROWSER','status':'LOADED',
             'tab_id':'fixture','url':'https://example.org/','generation':1}
    cancel=threading.Event()
    budget=NS(cancellation_event=cancel,deadline_monotonic=time.monotonic()+20,check_active=Mock())
    host=Mock()
    host.call.side_effect=[{'ok':True,'request_id':'r'},
        {'ok':True,'status':'EMPTY_SAMPLE'},context,{'ok':True},context,
        {'ok':True,'fusion':{'status':'EMPTY_SAMPLE','ocr_rows':[]}}]
    assert read_active_browser(host,context,budget)['status']=='EMPTY_SAMPLE'
    data=host.call.call_args_list[3].args[2]
    assert data['task_cancel'] is cancel
    assert data['task_deadline']<=budget.deadline_monotonic
