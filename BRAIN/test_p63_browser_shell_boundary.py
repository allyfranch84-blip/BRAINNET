"""Shell ingress regression; native host and sequence simulated."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from BRAINNET import BrainnetBridge


class ShellBrowserBoundaryTests(unittest.TestCase):
    def fixture(self):
        return SimpleNamespace(_window=object(), _embedded_browser_lock=threading.Lock(),
                               _embedded_browser=Mock(), _browser_goal_sequence=None,
                               _browser_goal_tracker=None)

    def test_internal_actions_blocked_before_host_initialization(self):
        bridge=SimpleNamespace()
        for action in ('pointer_job_start','pointer_job_poll','local_motor_start',
                       'local_motor_poll','visible_read_start','visible_read_poll',
                       'document_list','document_query','active_context','status_all',
                       'arbitrary',None,[],{},True):
            with self.subTest(action=action):
                result=BrainnetBridge.browser_tab(bridge,action,'web-fixture',{'authorized':True})
                self.assertFalse(result['ok'])
                self.assertEqual(result['status'],'ACTION_BLOCKED')

    def test_blocked_action_never_calls_host_or_sequence(self):
        bridge=self.fixture()
        bridge._browser_goal_sequence=Mock()
        result=BrainnetBridge.browser_tab(bridge,'local_motor_start','web-fixture',{'authorized':True})
        self.assertFalse(result['ok'])
        bridge._embedded_browser.call.assert_not_called()
        bridge._browser_goal_sequence.observe.assert_not_called()

    def test_existing_gui_actions_preserve_host_contract(self):
        for action in ('show','hide','status','close','navigate','back','forward','reload','stop',
                       'observe','observe_off','read_page','capture_viewport','capture_preview',
                       'capture_clear','fuse_viewport','perception_auto_on','perception_auto_off',
                       'hit_test_sample'):
            with self.subTest(action=action):
                bridge=self.fixture()
                payload={'fixture':True}
                response={'ok':True,'status':'fixture'}
                bridge._embedded_browser.call.return_value=response
                self.assertIs(BrainnetBridge.browser_tab(bridge,action,'web-fixture',payload),response)
                bridge._embedded_browser.call.assert_called_once_with(action,'web-fixture',payload)

    def test_manual_navigation_cancels_matching_sequence(self):
        bridge=self.fixture()
        sequence=Mock(tab_id='web-fixture')
        bridge._browser_goal_sequence=sequence
        bridge._embedded_browser.call.return_value={'ok':True}
        BrainnetBridge.browser_tab(bridge,'navigate','web-fixture',{'url':'https://example.org/'})
        sequence.cancel.assert_called_once_with('BROWSER_NAVIGATE')

    def test_status_cancels_sequence_without_advancing_it(self):
        bridge=self.fixture()
        sequence=Mock()
        bridge._browser_goal_sequence=sequence
        response={'ok':True,'status':'LOADED'}
        bridge._embedded_browser.call.return_value=response
        result=BrainnetBridge.browser_tab(bridge,'status','web-fixture',{})
        self.assertEqual(result['status'],'LOADED')
        self.assertEqual(result['browser_goal_sequence']['stage'],'CANCELLED')
        sequence.cancel.assert_called_once_with('AUTHORITY_REQUIRED')
        sequence.observe.assert_not_called()

    def test_unavailable_window_still_reports_unavailable(self):
        bridge=SimpleNamespace(_window=None)
        result=BrainnetBridge.browser_tab(bridge,'show','web-fixture',{})
        self.assertFalse(result['ok'])
        self.assertIn('indisponível',result['error'])


if __name__=='__main__':
    unittest.main()

def test_persistent_profile_path(monkeypatch,tmp_path):
    from embedded_browser import browser_profile_path
    monkeypatch.delenv('BRAINNET_BROWSER_PROFILE',raising=False)
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    expected=tmp_path/'BRAINNET'/'Navegador'/'WebView2'
    assert browser_profile_path()==expected
    monkeypatch.setenv('BRAINNET_BROWSER_PROFILE',str(expected))
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path/'scratch'))
    assert browser_profile_path()==expected
