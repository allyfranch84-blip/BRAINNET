"""Isolated contract tests: no kernel, GUI, model or physical effects."""
import time
import threading
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock, patch
from browser_task_plan import resume


class BrowserTaskLifecycleTests(TestCase):
    def fixture(self, *, phase='PROPOSED', op='write'):
        ctx={'kind':'NATIVE_TAB','status':'LOADED','tab_id':'a','url':'https://example.org/','generation':1}
        p={'steps':[{'op':op}], 'frames':[NS(operation=op,postconditions=('verified',))],
           'recipient':'','index':0,'chat':'chat','expires':time.monotonic()+60,
           'phase':phase,'context':ctx,'receipts':[],'sequence':None,'nav_count':1,
           'search_url':'https://example.org/'}
        b=NS(_active_workspace_chat='chat',_browser_task_plan=p,_browser_goal_sequence=None,
             _situated_web_request=Mock(return_value={'status':'EFFECT_VERIFIED','composition_receipt':{'insert_requested':True,'exact':True,'focused':True,'submit_requested':False}}))
        return b,p,ctx,NS(check_active=Mock())

    @patch('execution_authority.require_action_allowed')
    def test_concurrent_resume_does_not_duplicate_effect(self, authority):
        b,p,ctx,budget=self.fixture()
        entered=threading.Event();release=threading.Event()
        def adapter(*args,**kwargs):
            entered.set()
            if not release.wait(2):raise AssertionError('fixture timeout')
            return {'status':'EFFECT_VERIFIED','composition_receipt':{'insert_requested':True,'exact':True,'focused':True,'submit_requested':False}}
        b._situated_web_request.side_effect=adapter
        result=[]
        t=threading.Thread(target=lambda:result.append(resume(b,ctx,budget)))
        t.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(resume(b,ctx,budget)['status'],'PLAN_WAITING')
        finally:
            release.set();t.join(2)
        self.assertFalse(t.is_alive())
        self.assertEqual(result[0]['status'],'PLAN_COMPLETED')
        self.assertEqual(b._situated_web_request.call_count,1)
        self.assertIsNone(b._browser_task_plan)

    @patch('execution_authority.require_action_allowed')
    def test_ambiguous_exception_cannot_replay(self, authority):
        b,p,ctx,budget=self.fixture()
        b._situated_web_request.side_effect=RuntimeError('adapter interrupted')
        with self.assertRaises(RuntimeError):resume(b,ctx,budget)
        self.assertIsNone(b._browser_task_plan)
        self.assertEqual(resume(b,ctx,budget)['status'],'TARGET_REQUIRED')
        self.assertEqual(b._situated_web_request.call_count,1)

    def test_terminal_navigation_without_loaded_context(self):
        for status in ('TAB_CLOSED','NAVIGATION_FAILED','VERIFICATION_EXPIRED','DESTINATION_UNCONFIRMED'):
            with self.subTest(status=status):
                b,p,ctx,budget=self.fixture(phase='NAVIGATION')
                tracker=NS(summary=lambda:{'status':status})
                p['tracker']=b._browser_goal_tracker=tracker
                self.assertEqual(resume(b,None,budget)['status'],'PARTIAL')
                self.assertIsNone(b._browser_task_plan)
                b._situated_web_request.assert_not_called()

    def test_pending_navigation_is_preserved(self):
        b,p,ctx,budget=self.fixture(phase='NAVIGATION')
        p['tracker']=b._browser_goal_tracker=NS(summary=lambda:{'status':'PENDING'})
        self.assertEqual(resume(b,None,budget)['status'],'PLAN_WAITING')
        self.assertIs(b._browser_task_plan,p)
        b._situated_web_request.assert_not_called()

    @patch('execution_authority.require_action_allowed')
    def test_replacement_is_not_cleared_or_executed(self, authority):
        b,p,ctx,budget=self.fixture()
        replacement={'phase':'PROPOSED'}
        def adapter(*args,**kwargs):
            b._browser_task_plan=replacement
            return {'status':'EFFECT_VERIFIED','composition_receipt':{'insert_requested':True,'exact':True,'focused':True,'submit_requested':False}}
        b._situated_web_request.side_effect=adapter
        self.assertEqual(resume(b,ctx,budget)['status'],'TARGET_CHANGED')
        self.assertIs(b._browser_task_plan,replacement)
        self.assertEqual(b._situated_web_request.call_count,1)

    def test_cancelled_sequence_does_not_wait_for_tab(self):
        b,p,ctx,budget=self.fixture(phase='NAVIGATION')
        cancelled=threading.Event();cancelled.set()
        p['sequence']=b._browser_goal_sequence=NS(cancelled=cancelled)
        self.assertEqual(resume(b,None,budget)['status'],'CANCELLED')
        self.assertIsNone(b._browser_task_plan)
        b._situated_web_request.assert_not_called()

    @patch('execution_authority.require_action_allowed',side_effect=PermissionError('not authorized'))
    def test_authority_still_required(self, authority):
        b,p,ctx,budget=self.fixture()
        with self.assertRaises(PermissionError):resume(b,ctx,budget)
        self.assertIsNone(b._browser_task_plan)
        b._situated_web_request.assert_not_called()

    @patch('execution_authority.require_action_allowed')
    def test_already_observed_search_needs_no_continuation(self, authority):
        b,p,ctx,budget=self.fixture(op='search')
        p['steps'][0]['value']='teste'
        ctx['url']='https://www.google.com/search?q=teste'
        b._contextual_site_navigation=Mock(return_value={
            'status':'OBSERVED','reply':'Pesquisa carregada.',
            'browser_goal':{'method':'ALREADY_LOADED','verification':'DESTINATION_LOADED'}})
        r=resume(b,ctx,budget)
        self.assertEqual(r['status'],'PLAN_COMPLETED')
        self.assertEqual(r['task_plan']['receipts'],[{'op':'search','status':'SEARCH_LOADED'}])
        self.assertIsNone(b._browser_task_plan)
        b._situated_web_request.assert_not_called()

    @patch('execution_authority.require_action_allowed')
    def test_observed_search_receipt_does_not_override_context(self, authority):
        b,p,ctx,budget=self.fixture(op='search')
        p['steps'][0]['value']='teste'
        b._contextual_site_navigation=Mock(return_value={
            'status':'OBSERVED','reply':'Pesquisa carregada.',
            'browser_goal':{'method':'ALREADY_LOADED','verification':'DESTINATION_LOADED'}})
        r=resume(b,ctx,budget)
        self.assertEqual(r['task_plan']['phase'],'NAVIGATION')
        self.assertEqual(r['task_plan']['completed'],0)
        self.assertEqual(resume(b,ctx,budget)['status'],'TARGET_CHANGED')
        b._situated_web_request.assert_not_called()
