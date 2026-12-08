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


    def test_scope_loss_during_write_never_accepts_receipt(self):
        for change in ('chat','expiry'):
            with self.subTest(change=change):
                bridge,plan,ctx,budget=self.fixture(('write','send'))
                def effect(*args,**kwargs):
                    if change=='chat':bridge._active_workspace_chat='other'
                    else:plan['expires']=time.monotonic()-1
                    return {'status':'EFFECT_VERIFIED','composition_receipt':{
                        'insert_requested':True,'exact':True,'focused':True,'submit_requested':False}}
                bridge._situated_web_request.side_effect=effect
                with authorization_scope(threading.Event()):
                    result=resume(bridge,ctx,budget)
                self.assertEqual(result['status'],'TARGET_CHANGED')
                self.assertEqual(result['task_plan']['completed'],0)
                self.assertEqual(result['task_plan']['receipts'],[])
                self.assertEqual(bridge._situated_web_request.call_count,1)
                self.assertIsNone(bridge._browser_task_plan)

    def test_read_reply_cannot_deliver_into_different_chat(self):
        bridge,plan,ctx,budget=self.fixture(('read_reply',))
        def observe(*args,**kwargs):
            bridge._active_workspace_chat='other'
            return {'status':'OBSERVED','reply':'private fixture response',
                    'dialogue_receipt':{'observed':True}}
        bridge._situated_web_request.side_effect=observe
        result=resume(bridge,ctx,budget)
        self.assertEqual(result['status'],'TARGET_CHANGED')
        self.assertNotIn('private fixture response',str(result))
        self.assertNotIn('dialogue_receipt',result)
        self.assertEqual(result['task_plan']['completed'],0)
        self.assertEqual(bridge._situated_web_request.call_count,1)

    @patch('situated_web_intent.situation')
    def test_scope_loss_during_post_send_observation_stops_dependents(self,situation):
        for change in ('chat','revoked'):
            with self.subTest(change=change):
                bridge,plan,ctx,budget=self.fixture(('send','read_reply'))
                token=threading.Event()
                bridge._situated_web_request.return_value={'status':'EFFECT_VERIFIED',
                    'submission_receipt':{'dispatch_confirmed':True,'editor_cleared':True}}
                def observe(*args,**kwargs):
                    if change=='chat':bridge._active_workspace_chat='other'
                    else:token.set()
                    return ctx
                situation.side_effect=observe
                with authorization_scope(token):
                    result=resume(bridge,ctx,budget)
                self.assertEqual(result['status'],'TARGET_CHANGED' if change=='chat' else 'PARTIAL')
                self.assertFalse(result['goal_verified'])
                self.assertEqual(bridge._situated_web_request.call_count,1)
                self.assertIsNone(bridge._browser_task_plan)


    def test_late_observation_never_returns_content(self):
        bridge,plan,ctx,budget=self.fixture(('read_reply',))
        clock=[100.]
        plan['expires']=200.
        budget.deadline_monotonic=160.
        def observe(*args,**kwargs):
            clock[0]=105.1
            return {'status':'OBSERVED','reply':'late fixture text',
                    'dialogue_receipt':{'observed':True}}
        bridge._situated_web_request.side_effect=observe
        with patch('browser_task_plan.time.monotonic',side_effect=lambda:clock[0]):
            result=resume(bridge,ctx,budget)
        self.assertEqual(result['status'],'PARTIAL')
        self.assertNotIn('late fixture text',str(result))
        self.assertEqual(result['task_plan']['completed'],0)
        self.assertEqual(result['task_plan']['receipts'],[])
        self.assertEqual(bridge._situated_web_request.call_count,1)
        self.assertIsNone(bridge._browser_task_plan)

    @patch('situated_web_intent.situation')
    def test_dependent_step_does_not_cross_document_boundary(self,situation):
        for change in ('missing','tab','url','generation','loading'):
            with self.subTest(change=change):
                bridge,plan,ctx,budget=self.fixture(('send','read_reply'))
                bridge._situated_web_request.return_value={'status':'EFFECT_VERIFIED',
                    'submission_receipt':{'dispatch_confirmed':True,'editor_cleared':True}}
                current=dict(ctx)
                if change=='missing':current=None
                elif change=='tab':current['tab_id']='other'
                elif change=='url':current['url']='https://example.org/other'
                elif change=='generation':current['generation']+=1
                else:current['status']='LOADING'
                situation.return_value=current
                with authorization_scope(threading.Event()):
                    result=resume(bridge,ctx,budget)
                self.assertEqual(result['status'],'TARGET_CHANGED')
                self.assertEqual(result['task_plan']['completed'],1)
                self.assertFalse(result['goal_verified'])
                self.assertFalse(result['submission_receipt']['delivery_verified'])
                self.assertEqual(bridge._situated_web_request.call_count,1)
                self.assertIsNone(bridge._browser_task_plan)
