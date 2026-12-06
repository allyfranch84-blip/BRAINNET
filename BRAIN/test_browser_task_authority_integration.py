"""Kernel-consumed browser plan contract tests; adapters simulated, authority real."""
import threading
import time
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock, patch

from browser_task_plan import resume
from execution_authority import authorization_scope


class BrowserTaskAuthorityIntegrationTests(TestCase):
    def fixture(self, ops=('send',)):
        ctx={'kind':'NATIVE_TAB','status':'LOADED','tab_id':'a',
             'url':'https://example.org/','generation':1}
        plan={'steps':[{'op':op} for op in ops],
              'frames':[NS(operation=op,postconditions=('verified',)) for op in ops],
              'recipient':'','index':0,'chat':'chat','expires':time.monotonic()+60,
              'phase':'PROPOSED','context':dict(ctx),'receipts':[]}
        bridge=NS(_active_workspace_chat='chat',_browser_task_plan=plan,
                  _situated_web_request=Mock(),_embedded_browser=None)
        budget=NS(check_active=Mock(),deadline_monotonic=time.monotonic()+1,
                  cancellation_event=threading.Event())
        return bridge,plan,ctx,budget

    def test_dispatch_without_effect_is_terminal_and_not_replayed(self):
        bridge,plan,ctx,budget=self.fixture(('send','read_reply'))
        bridge._situated_web_request.return_value={'status':'GOAL_UNVERIFIED',
            'submission_receipt':{'dispatch_confirmed':True,'editor_cleared':False}}
        with authorization_scope(threading.Event()):
            result=resume(bridge,ctx,budget)
            self.assertEqual(resume(bridge,ctx,budget)['status'],'TARGET_REQUIRED')
        self.assertEqual(result['status'],'GOAL_UNVERIFIED')
        self.assertFalse(result['goal_verified'])
        self.assertEqual(result['task_plan']['completed'],0)
        receipt=result['task_plan']['receipts'][0]
        self.assertTrue(receipt['dispatch_confirmed'])
        self.assertFalse(receipt['effect_verified'])
        self.assertFalse(receipt['delivery_verified'])
        self.assertEqual(bridge._situated_web_request.call_count,1)

    @patch('situated_web_intent.situation',return_value=None)
    def test_cleared_editor_does_not_verify_delivery(self, situation):
        bridge,plan,ctx,budget=self.fixture()
        bridge._situated_web_request.return_value={'status':'EFFECT_VERIFIED',
            'submission_receipt':{'dispatch_confirmed':True,'editor_cleared':True}}
        with authorization_scope(threading.Event()):
            result=resume(bridge,ctx,budget)
        self.assertEqual(result['status'],'GOAL_UNVERIFIED')
        self.assertFalse(result['goal_verified'])
        self.assertTrue(result['task_plan']['receipts'][0]['effect_verified'])
        self.assertFalse(result['submission_receipt']['delivery_verified'])

    def test_no_command_authority_no_effect(self):
        bridge,plan,ctx,budget=self.fixture(('write',))
        with self.assertRaises(PermissionError):
            resume(bridge,ctx,budget)
        bridge._situated_web_request.assert_not_called()
        self.assertIsNone(bridge._browser_task_plan)

    def test_revocation_after_first_effect_stops_dependent_step(self):
        bridge,plan,ctx,budget=self.fixture(('write','send'))
        token=threading.Event()
        def effect(*args,**kwargs):
            token.set()
            return {'status':'EFFECT_VERIFIED'}
        bridge._situated_web_request.side_effect=effect
        with authorization_scope(token):
            result=resume(bridge,ctx,budget)
        self.assertEqual(result['status'],'PARTIAL')
        self.assertFalse(result['goal_verified'])
        self.assertEqual(bridge._situated_web_request.call_count,1)
        self.assertIsNone(bridge._browser_task_plan)

    def test_replacement_cannot_overlap_old_consumer(self):
        bridge,plan,ctx,budget=self.fixture(('write',))
        entered=threading.Event();release=threading.Event()
        other,second,_,_=self.fixture(('write',))
        def adapter(*args,**kwargs):
            entered.set()
            if not release.wait(2):raise AssertionError('fixture timeout')
            return {'status':'EFFECT_VERIFIED'}
        bridge._situated_web_request.side_effect=adapter
        output=[]
        def worker():
            with authorization_scope(threading.Event()):
                output.append(resume(bridge,ctx,budget))
        t=threading.Thread(target=worker);t.start()
        try:
            self.assertTrue(entered.wait(2))
            bridge._browser_task_plan=second
            with authorization_scope(threading.Event()):
                self.assertEqual(resume(bridge,ctx,budget)['status'],'PLAN_WAITING')
        finally:
            release.set();t.join(2)
        self.assertFalse(t.is_alive())
        self.assertEqual(output[0]['status'],'TARGET_CHANGED')
        self.assertIs(bridge._browser_task_plan,second)
        self.assertEqual(bridge._situated_web_request.call_count,1)

    def test_revoked_token_cannot_resume(self):
        bridge,plan,ctx,budget=self.fixture(('write',))
        token=threading.Event();token.set()
        with authorization_scope(token),self.assertRaises(PermissionError):
            resume(bridge,ctx,budget)
        bridge._situated_web_request.assert_not_called()
        self.assertIsNone(bridge._browser_task_plan)
