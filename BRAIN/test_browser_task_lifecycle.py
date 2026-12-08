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


def test_browser_progress_is_owned_by_chat_and_tab():
    from browser_task_continuation import progress,public_task_progress
    grant=NS(chat='chat',tab_id='tab')
    plan={'task_id':'task'}
    bridge=NS(_active_workspace_chat='chat',_browser_task_progress={
        'task_id':'task','chat':'chat','tab_id':'tab','status':'WAIT_SEARCH',
        'detail':'Waiting','receipts':[{'op':'search','status':'SEARCH_LOADED'}]})
    progress(bridge,plan,grant,'PLAN_COMPLETED','Done')
    assert public_task_progress(bridge,'tab')=={
        'task_id':'task','status':'PLAN_COMPLETED','detail':'Done',
        'receipts':[{'op':'search','status':'SEARCH_LOADED'}]}
    assert public_task_progress(bridge,'other') is None
    bridge._active_workspace_chat='other'
    progress(bridge,plan,grant,'PARTIAL','Old')
    assert public_task_progress(bridge,'tab') is None
    assert bridge._browser_task_progress['status']=='PLAN_COMPLETED'
    bridge._browser_task_progress={}
    bridge._active_workspace_chat='chat'
    progress(bridge,plan,grant,'PARTIAL','Old')
    assert public_task_progress(bridge,'tab') is None


def test_unscoped_legacy_progress_is_not_public():
    from browser_task_continuation import public_task_progress
    bridge=NS(_active_workspace_chat=None,_browser_task_progress={
        'task_id':'old','tab_id':'tab','status':'PLAN_COMPLETED'})
    assert public_task_progress(bridge,'tab') is None


def test_native_shell_poll_cannot_deliver_previous_chat_receipts(monkeypatch):
    import ast
    import sys
    from pathlib import Path
    from contextlib import nullcontext
    from browser_task_continuation import public_task_progress
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='browser_tab')
    env={'logger':Mock()}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'browser_tab','exec'),env)
    monkeypatch.setitem(sys.modules,'embedded_browser',NS(EmbeddedBrowser=Mock()))
    for change in (False,True):
        tracker=NS(observe=Mock(return_value=None))
        b=NS(_window=object(),_embedded_browser_lock=nullcontext(),
            _active_workspace_chat='chat',_browser_goal_tracker=tracker,
            _browser_task_progress={'task_id':'task','tab_id':'tab','chat':'chat',
                                    'status':'PLAN_COMPLETED','detail':'Done'})
        def native(*args):
            if change:b._active_workspace_chat='other'
            return {'ok':True,'status':'LOADED'}
        b._embedded_browser=NS(call=Mock(side_effect=native))
        result=env['browser_tab'](b,'status','tab')
        assert ('browser_task_progress' in result) is not change
        assert tracker.observe.call_count==(0 if change else 1)
        if not change:
            assert 'chat' not in result['browser_task_progress']
            assert 'tab_id' not in result['browser_task_progress']


def test_workspace_switch_clears_browser_task_receipt_and_tracker():
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
            and n.name=='workspace_chat_activate')
    guard=next(n for n in ast.walk(fn) if isinstance(n,ast.If)
               and 'chat_id != getattr' in ast.unparse(n.test))
    targets={ast.unparse(target):ast.unparse(n.value) for n in guard.body
             if isinstance(n,ast.Assign) for target in n.targets}
    assert targets['self._browser_task_progress']=='{}'
    assert targets['self._browser_goal_tracker']=='None'
