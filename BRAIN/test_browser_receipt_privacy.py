"""Navigation receipt privacy and identity; no live browser effects."""
from types import SimpleNamespace
from unittest.mock import Mock, patch
import threading

from browser_goal_planner import BrowserGoalTracker, WebGoal, public_navigation_receipt
from BRAINNET import BrainnetBridge

URL = 'https://example.org/private-fixture?q=synthetic-secret#fixture'


def observed_tracker():
    tracker = BrowserGoalTracker()
    tracker.request(WebGoal(URL), 'NAVIGATE_ACTIVE', tab_id='fixture', previous_generation=1)
    return tracker


def loaded():
    return {'ok': True, 'visible': True, 'status': 'LOADED', 'url': URL, 'generation': 2}


def test_projection_preserves_internal_identity():
    tracker = observed_tracker()
    receipt = tracker.observe('status', 'fixture', loaded())
    public = public_navigation_receipt(receipt)
    assert set(public) == {'status', 'method', 'goal', 'goal_verified', 'content_verified'}
    assert public['status'] == 'DESTINATION_LOADED'
    assert public['goal_verified'] is True
    assert public['content_verified'] is False
    assert tracker.summary()['url'] == URL
    assert tracker.summary()['tab_id'] == 'fixture'
    assert tracker.summary()['generation'] == 2
    assert 'synthetic-secret' not in repr(public)
    public['status'] = 'fixture'
    assert tracker.summary()['status'] == 'DESTINATION_LOADED'


def test_pending_expired_and_unknown_fields():
    now = [0]
    tracker = BrowserGoalTracker(clock=lambda: now[0])
    tracker.request(WebGoal(URL), 'INITIAL_TAB')
    assert public_navigation_receipt(tracker.summary())['status'] == 'PENDING'
    now[0] = 46
    assert public_navigation_receipt(tracker.summary())['status'] == 'VERIFICATION_EXPIRED'
    assert public_navigation_receipt(None) is None
    assert public_navigation_receipt({'status': 'PENDING', 'arbitrary': URL}) == {'status': 'PENDING'}


def test_shell_receipt_does_not_export_identity():
    tracker = observed_tracker()
    bridge = SimpleNamespace(_window=object(), _embedded_browser_lock=threading.Lock(),
        _embedded_browser=Mock(), _browser_goal_tracker=tracker, _browser_goal_sequence=None)
    bridge._embedded_browser.call.return_value = loaded()
    result = BrainnetBridge.browser_tab(bridge, 'status', 'fixture', {})
    assert result['url'] == URL  # Existing native tab state is unchanged.
    receipt = result['browser_goal_verification']
    assert receipt['status'] == 'DESTINATION_LOADED'
    assert not {'url', 'tab_id', 'generation'} & receipt.keys()
    assert tracker.summary()['url'] == URL


def test_lab_receipt_does_not_export_identity():
    tracker = observed_tracker()
    tracker.observe('status', 'fixture', loaded())
    bridge = SimpleNamespace(_browser_goal_tracker=tracker, _browser_goal_sequence=None)
    result = BrainnetBridge.navigation_lab_status(bridge)
    assert result['ok']
    assert result['tracker']['status'] == 'DESTINATION_LOADED'
    assert 'synthetic-secret' not in repr(result)
    assert tracker.summary()['generation'] == 2
