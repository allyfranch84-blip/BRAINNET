"""Command authority is mandatory even when a task budget is absent."""
import threading
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from BRAINNET import BrainnetBridge, _shell_browser_for_command
from adaptive_resource_controller import current_task_budget
from execution_authority import authorization_scope

URL = 'https://example.org/'


@pytest.mark.parametrize('route', ['initial', 'create', 'active', 'loaded'])
@pytest.mark.parametrize('grant', ['absent', 'revoked', 'live'])
def test_navigation_authority_without_budget(route, grant):
    host = Mock()
    context = {'ok': True, 'scope': 'NONE'} if route == 'create' else {
        'ok': True, 'scope': 'INTERNAL_BROWSER', 'tab_id': 'fixture',
        'status': 'LOADED', 'url': URL if route == 'loaded' else 'https://other.org/',
        'generation': 2}
    host.call.side_effect = [context, {'ok': True}]
    bridge = NS(_window=object(), _embedded_browser=host, _browser_goal_tracker=None)
    shell = {'local_start': True, 'tab_id': 'fixture'} if route == 'initial' else None
    token = None if grant == 'absent' else threading.Event()
    if grant == 'revoked':
        token.set()
    bm = current_task_budget.set(None)
    sm = _shell_browser_for_command.set(shell)
    try:
        with authorization_scope(token):
            if route != 'loaded' and grant != 'live':
                with pytest.raises(PermissionError):
                    BrainnetBridge._contextual_site_navigation(bridge, URL)
                assert bridge._browser_goal_tracker is None
                assert all(c.args[0] == 'active_context' for c in host.call.call_args_list)
                return
            result = BrainnetBridge._contextual_site_navigation(bridge, URL)
            if route == 'loaded':
                assert result['status'] == 'OBSERVED'
                assert bridge._browser_goal_tracker is None
                host.call.assert_called_once_with('active_context')
            elif route == 'initial':
                assert result['browser_navigation']['url'] == URL
                host.call.assert_not_called()
            elif route == 'create':
                assert result['browser_tab']['url'] == URL
                host.call.assert_called_once_with('active_context')
            else:
                assert result['status'] == 'BROWSER_REQUESTED'
                host.call.assert_called_with('navigate', 'fixture',
                    {'url': URL, 'expected_url': 'https://other.org/', 'expected_generation': 2})
    finally:
        _shell_browser_for_command.reset(sm)
        current_task_budget.reset(bm)
