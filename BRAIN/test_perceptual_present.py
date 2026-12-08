"""Independent sensor fusion contract. No Windows input or live sensors."""
from perceptual_present import PerceptualPresent


def make():
    time=[10.]
    present=PerceptualPresent(None,clock=lambda:time[0])
    window={'hwnd':41,'pid':2,'started':1.,'owned':False,'minimized':False,'app':'paint.exe','rect':(0,0,100,100)}
    present.publish('windows',{'windows':[window]},9.8,9.9)
    present.publish('spatial',{'foreground':41,'cursor':{}},9.95,10.)
    return present,time,window


def test_zero_focus_is_transition_not_disappearance():
    present,time,window=make()
    time[0]=10.1
    present.publish('spatial',{'foreground':0,'cursor':{}},10.,10.1)
    state=present.snapshot()
    assert state['focus_state']=='TRANSITION'
    assert state['external_foreground'] is None
    assert state['last_external']==window
    assert state['action_authorized'] is False


def test_old_sensor_result_cannot_replace_newer_evidence():
    present,time,window=make()
    assert present.publish('spatial',{'foreground':0},9.8,9.9) is False
    assert present.snapshot()['foreground']==41


def test_window_reuse_or_closure_invalidates_recent_external_context():
    present,time,window=make()
    time[0]=10.1
    present.publish('spatial',{'foreground':0},10.,10.1)
    present.publish('windows',{'windows':[{**window,'started':2.}]},10.,10.1)
    assert present.snapshot()['last_external'] is None


def test_stale_inventory_does_not_authorize_context_or_preserve_fresh_claim():
    present,time,window=make()
    time[0]=13.
    state=present.snapshot()
    assert state['windows']==[] and state['last_external'] is None
    assert state['channels']['windows']['status']=='STALE'
    assert state['channels']['spatial']['status']=='STALE'


def test_uia_evidence_is_not_current_after_switch():
    present,time,window=make()
    present.publish('uia',{'status':'OBSERVED','window':window,'count':2},9.9,10.)
    assert present.snapshot()['channels']['uia']['status']=='OBSERVED'
    time[0]=10.1
    present.publish('spatial',{'foreground':0},10.,10.1)
    assert present.snapshot()['channels']['uia']['status']=='CONTEXT_CHANGED'


def test_monitor_query_excludes_minimized_and_outside_windows():
    from perceptual_present import describe_monitor
    present,time,window=make()
    present.publish('spatial',{'foreground':41,'cursor':{},'monitors':[{'device':'DISPLAY2','rect':(100,0,200,100)}]},9.95,10.)
    present.publish('windows',{'windows':[dict(window,z_index=0),dict(window,hwnd=42,app='visible.exe',rect=(100,0,200,100),z_index=1),dict(window,hwnd=43,app='hidden.exe',rect=(100,0,200,100),minimized=True,z_index=2)]},9.9,10.)
    reply=describe_monitor(present.snapshot(),2)['reply']
    assert 'visible.exe' in reply and 'hidden.exe' not in reply and 'paint.exe' not in reply


def test_focus_return_does_not_revive_prior_uia_sample():
    present,time,window=make()
    present.publish('uia',{'status':'OBSERVED','window':window,'count':2},9.9,10.)
    assert present.snapshot()['channels']['uia']['status']=='OBSERVED'
    time[0]=10.1
    present.publish('spatial',{'foreground':42},10.,10.1)
    time[0]=10.2
    present.publish('spatial',{'foreground':41},10.1,10.2)
    assert present.snapshot()['channels']['uia']['status']=='CONTEXT_CHANGED'
    assert present.observation_receipt()['channels']['uia']['status']=='CONTEXT_CHANGED'
    # Even a late-returning UIA scan started before the transition is not fresh.
    time[0]=10.3
    present.publish('uia',{'status':'OBSERVED','window':window,'count':2},10.05,10.3)
    assert present.snapshot()['channels']['uia']['status']=='CONTEXT_CHANGED'
    time[0]=10.4
    present.publish('uia',{'status':'OBSERVED','window':window,'count':2},10.31,10.4)
    assert present.snapshot()['channels']['uia']['status']=='OBSERVED'


def test_unobserved_focus_gap_does_not_revalidate_old_uia():
    present,time,window=make()
    present.publish('uia',{'status':'OBSERVED','window':window,'count':2},9.9,10.)
    time[0]=10.8
    present.publish('spatial',{'foreground':41},10.7,10.8)
    assert present.snapshot()['channels']['uia']['status']=='CONTEXT_CHANGED'


def test_ordinary_spatial_updates_preserve_current_uia():
    present,time,window=make()
    present.publish('uia',{'status':'OBSERVED','window':window,'count':2},9.9,10.)
    time[0]=10.1
    present.publish('spatial',{'foreground':41},10.,10.1)
    assert present.snapshot()['channels']['uia']['status']=='OBSERVED'


import unittest
from unittest.mock import Mock
from uia_chat_readonly import scan_explicit_window


def _external_fixture_pid():
    # Never collide with the runner's own PID; no native process is inspected.
    import os
    return 1 if os.getpid()!=1 else 2


class ExplicitUIAFreshnessTests(unittest.TestCase):
    def test_late_scan_does_not_return_raw_or_summary_evidence(self):
        now=[10.]
        window={'hwnd':42,'pid':_external_fixture_pid(),'started':123.0,'rect':(0,0,100,100)}
        def scan(*a,**kw):
            now[0]=15.01
            return [{'control_type':'EditControl','rect':(1,1,9,9)}]
        r=scan_explicit_window(42,_external_fixture_pid(),scanner=scan,provider_available=True,
                               inspector=lambda _:window,clock=lambda:now[0],keep_rows=True)
        self.assertEqual(r['status'],'OBSERVATION_EXPIRED',r)
        self.assertIsNone(r['control_count'])
        self.assertNotIn('rows',r)
        self.assertFalse(r['execution_authorized'])

    def test_late_revalidation_does_not_return_evidence(self):
        now=[10.]
        window={'hwnd':42,'pid':_external_fixture_pid(),'started':123.0,'rect':(0,0,100,100)}
        count=[0]
        def inspect(_):
            count[0]+=1
            if count[0]==2:now[0]=16.
            return window
        r=scan_explicit_window(42,_external_fixture_pid(),scanner=lambda *a,**k:[{'control_type':'EditControl'}],
            provider_available=True,inspector=inspect,clock=lambda:now[0],keep_rows=True)
        self.assertEqual(r['status'],'OBSERVATION_EXPIRED',r)
        self.assertNotIn('rows',r)
        self.assertEqual(r['examples'],[])

    def test_initial_inspection_expiry_prevents_scan(self):
        now=[10.]
        scan=Mock()
        def inspect(_):
            now[0]=16.
            return {'hwnd':42,'pid':_external_fixture_pid(),'started':123.0,'rect':(0,0,100,100)}
        r=scan_explicit_window(42,_external_fixture_pid(),scanner=scan,provider_available=True,
            inspector=inspect,clock=lambda:now[0])
        self.assertEqual(r['status'],'OBSERVATION_EXPIRED',r)
        scan.assert_not_called()

    def test_binding_rejects_numeric_aliases_and_invalid_lifetimes(self):
        from uia_chat_readonly import window_binding
        window={'hwnd':42,'pid':_external_fixture_pid(),'started':123.,'rect':(0,0,100,100)}
        self.assertEqual(window_binding(window),window)
        for change in ({'hwnd':42.0},{'pid':float(_external_fixture_pid())},{'started':True},
                       {'started':float('inf')},{'started':0},{'hwnd':-1}):
            with self.subTest(change=change):
                self.assertIsNone(window_binding({**window,**change}))



def test_explicit_world_discards_expired_interpretation_before_learning(tmp_path,monkeypatch):
    import ui_world_model as world
    now=[10.]
    window={'hwnd':42,'pid':_external_fixture_pid(),'started':123.,'rect':(0,0,100,100)}
    original=world.interpret_ui_world
    def slow(**kwargs):
        result=original(**kwargs)
        now[0]=15.1
        return result
    learner=Mock(side_effect=AssertionError('stale learning'))
    monkeypatch.setattr(world,'interpret_ui_world',slow)
    monkeypatch.setattr(world,'learn_from_world',learner)
    r=world.observe_explicit_window_world(42,_external_fixture_pid(),
        scanner=lambda *a,**k:[{'control_type':'ButtonControl','rect':(1,1,9,9)}],
        provider_available=True,inspector=lambda _:window,clock=lambda:now[0],
        learn_dir=tmp_path)
    assert r['status']=='OBSERVATION_EXPIRED', r
    assert 'graph' not in r and 'rows' not in r and not r['execution_authorized']
    learner.assert_not_called()
    assert list(tmp_path.iterdir())==[]


def test_explicit_world_rejects_changed_binding_before_interpretation(monkeypatch):
    import ui_world_model as world
    window={'hwnd':42,'pid':_external_fixture_pid(),'started':123.,'rect':(0,0,100,100)}
    bindings=iter([window,window,{**window,'started':124.}])
    interpret=Mock(side_effect=AssertionError('stale interpretation'))
    monkeypatch.setattr(world,'interpret_ui_world',interpret)
    r=world.observe_explicit_window_world(42,_external_fixture_pid(),
        scanner=lambda *a,**k:[{'control_type':'ButtonControl','rect':(1,1,9,9)}],
        provider_available=True,inspector=lambda _:next(bindings),clock=lambda:10.)
    assert r['status']=='CONTEXT_CHANGED' and 'graph' not in r, r
    interpret.assert_not_called()


def test_explicit_world_fresh_read_only_consumer_keeps_graph(monkeypatch):
    import ui_world_model as world
    window={'hwnd':42,'pid':_external_fixture_pid(),'started':123.,'rect':(0,0,100,100)}
    learner=Mock(side_effect=AssertionError('implicit learning'))
    monkeypatch.setattr(world,'learn_from_world',learner)
    r=world.observe_explicit_window_world(42,_external_fixture_pid(),
        scanner=lambda *a,**k:[{'control_type':'ButtonControl','rect':(1,1,9,9)}],
        provider_available=True,inspector=lambda _:window,clock=lambda:10.)
    assert 'graph' in r and 'rows' not in r and not r['execution_authorized'], r
    assert r['learned'] is None
    learner.assert_not_called()
