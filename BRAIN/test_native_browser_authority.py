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
