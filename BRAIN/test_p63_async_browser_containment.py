"""Minimum-cut containment tests; no native UI, network or real effects."""
import threading
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock

from adaptive_resource_controller import current_task_budget
from BRAINNET import BrainnetBridge
from browser_goal_planner import WebGoal, BrowserGoalTracker
from execution_authority import authorization_scope

URL='https://example.org/'


class AsyncBrowserContainmentTests(TestCase):
    def fixture(self):
        return NS(_window=object(),_embedded_browser_lock=threading.Lock(),
                  _embedded_browser=Mock(),_browser_goal_sequence=None,
                  _browser_goal_tracker=None)

    def test_composite_request_never_creates_sequence_even_with_live_command(self):
        for goal,kwargs in ((WebGoal(URL,'discover','fixture'),{'complete_discovery':True}),
                            (WebGoal(URL,'candidate','fixture'),{'complete_discovery':True}),
                            (WebGoal(URL,'search','fixture'),{'ordinal_intent':{'action':'follow_result','rank':1}})):
            with self.subTest(kind=goal.kind):
                b=self.fixture()
                marker=current_task_budget.set(NS(check_active=Mock(),task_id='fixture'))
                try:
                    with authorization_scope(threading.Event()):
                        result=BrainnetBridge._contextual_site_navigation(b,URL,goal=goal,**kwargs)
                finally:
                    current_task_budget.reset(marker)
                self.assertEqual(result['status'],'TARGET_REQUIRED')
                self.assertEqual(result['code'],'ASYNC_AUTHORITY_REQUIRED')
                self.assertFalse(result['dispatched'])
                self.assertFalse(result['goal_verified'])
                self.assertIsNone(b._browser_goal_sequence)
                self.assertIsNone(b._browser_goal_tracker)
                b._embedded_browser.call.assert_not_called()

    def test_residual_sequence_cancelled_before_host_and_never_observed(self):
        for action in ('show','status','close','hide','reload','read_page'):
            with self.subTest(action=action):
                b=self.fixture();seq=Mock(tab_id='fixture');b._browser_goal_sequence=seq
                cancelled=threading.Event()
                seq.cancel.side_effect=lambda *_:cancelled.set()
                def host_call(*_):
                    self.assertTrue(cancelled.is_set())
                    return {'ok':True,'status':'LOADED'}
                b._embedded_browser.call.side_effect=host_call
                token=threading.Event();token.set()
                with authorization_scope(token):
                    result=BrainnetBridge.browser_tab(b,action,'fixture',{'authorized':True})
                seq.observe.assert_not_called()
                seq.cancel.assert_called_once()
                b._embedded_browser.call.assert_called_once()
                if action in ('show','status','close','hide'):
                    self.assertEqual(result['browser_goal_sequence']['stage'],'CANCELLED')
                    self.assertFalse(result['browser_goal_sequence']['goal_verified'])

    def test_simple_navigation_preserves_authorized_dispatch(self):
        b=self.fixture();b._embedded_browser.call.side_effect=[
            {'ok':True,'scope':'INTERNAL_BROWSER','tab_id':'fixture','status':'LOADED',
             'url':'https://other.org/','generation':2}, {'ok':True}]
        marker=current_task_budget.set(NS(check_active=Mock(),task_id='fixture'))
        try:
            with authorization_scope(threading.Event()):
                result=BrainnetBridge._contextual_site_navigation(b,URL)
        finally:
            current_task_budget.reset(marker)
        self.assertEqual(result['status'],'BROWSER_REQUESTED')
        self.assertIsNone(b._browser_goal_sequence)
        self.assertEqual(b._browser_goal_tracker.summary()['status'],'PENDING')
        b._embedded_browser.call.assert_called_with('navigate','fixture',{
            'url':URL,'expected_url':'https://other.org/','expected_generation':2})

    def test_polling_retains_simple_tracker_receipt_without_identity_leak(self):
        b=self.fixture();b._browser_goal_sequence=Mock(tab_id='fixture')
        url=URL+'?private=fixture-only'
        b._browser_goal_tracker=BrowserGoalTracker()
        b._browser_goal_tracker.request(WebGoal(url),'NAVIGATE_ACTIVE',tab_id='fixture',previous_generation=2)
        b._embedded_browser.call.return_value={'ok':True,'visible':True,'status':'LOADED','url':url,'generation':3}
        result=BrainnetBridge.browser_tab(b,'status','fixture',{})
        self.assertEqual(result['browser_goal_verification']['status'],'DESTINATION_LOADED')
        self.assertNotIn('url',result['browser_goal_verification'])
        self.assertEqual(b._browser_goal_tracker.summary()['url'],url)
        b._browser_goal_sequence.observe.assert_not_called()
