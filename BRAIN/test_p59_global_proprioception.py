from unittest.mock import Mock
import pytest
from global_proprioception import GlobalProprioception,monitor_for,normalize_monitors,diagnostic_intent
from test_v97r22_production import make_bridge


def topology():
    return {'interactive_desktop_verified':True,'session_id':1,'desktop':'Default',
            'monitors':[{'device':'DISPLAY1','monitor_rect':(0,0,1920,1080),'work_rect':(0,0,1920,1040),'dpi':(96,96),'dpi_source':'test'},
                        {'device':'DISPLAY2','monitor_rect':(-1280,100,0,1124),'work_rect':(-1280,100,0,1084),'dpi':(120,120),'dpi_source':'test'}]}


def make():
    t=[10.]
    reader=Mock(return_value={'position':(-400,500),'foreground':{'hwnd':1,'pid':2}})
    state=GlobalProprioception(topology_reader=Mock(side_effect=topology),human_reader=reader,clock=lambda:t[0])
    return state,t,reader


def test_independent_cursor_monitor_identity_and_local_coordinates():
    state,t,reader=make();state.sample()
    state.record_agent((400,600),adapter='WINDOWS_VISUAL')
    result=state.snapshot();human,agent=result['cursors']
    assert result['status']=='OBSERVED' and len(result['monitors'])==2
    assert human['id']=='human_0' and human['monitor_id']=='DISPLAY2' and human['monitor_local']==[880,400]
    assert agent['id']=='agent_0' and agent['monitor_id']=='DISPLAY1' and agent['monitor_local']==[400,600]
    assert agent['control']=='OWNED_LOGICAL' and human['control']=='OBSERVED_ONLY'
    assert result['keyboard_effectors']==[]
    assert result['monitors'][1]['dpi_reported']==[120,120]


def test_monitor_boundary_gap_and_negative_coordinates():
    monitors=normalize_monitors(topology()['monitors'])
    assert monitor_for((-1,100),monitors)['id']=='DISPLAY2'
    assert monitor_for((0,100),monitors)['id']=='DISPLAY1'
    assert monitor_for((-1,0),monitors) is None


def test_human_movement_does_not_modify_agent_and_topology_is_cached():
    state,t,reader=make();state.sample();state.record_agent((100,100),adapter='WINDOWS_VISUAL')
    t[0]+=.5;reader.return_value={'position':(-300,500)}
    result=state.sample();human,agent=result['cursors']
    assert human['velocity_px_s']==[200.,0.]
    assert agent['position']==(100,100)
    state.topology_reader.assert_called_once()
    t[0]+=2;state.sample()
    assert state.topology_reader.call_count==2


def test_agent_crosses_monitor_without_moving_human():
    state,t,reader=make();state.sample()
    state.record_agent((-20,500),adapter='WINDOWS_VISUAL')
    t[0]+=.1;state.record_agent((20,500),adapter='WINDOWS_VISUAL')
    human,agent=state.snapshot()['cursors']
    assert human['position']==(-400,500)
    assert agent['monitor_id']=='DISPLAY1' and agent['velocity_px_s']==[400.,0.]


def test_topology_change_invalidates_prior_agent_assignment():
    state,t,reader=make();state.sample();state.record_agent((100,100),adapter='WINDOWS_VISUAL')
    state.topology_reader.side_effect=None
    state.topology_reader.return_value={**topology(),'monitors':[topology()['monitors'][0]]}
    result=state.sample(force=True);agent=result['cursors'][1]
    assert agent['status']=='GEOMETRY_CHANGED' and agent['monitor_id'] is None


def test_unknown_desktop_does_not_sample_human():
    state,t,reader=make()
    state.topology_reader.side_effect=None
    state.topology_reader.return_value={**topology(),'interactive_desktop_verified':False}
    result=state.sample()
    assert result['status']=='UNAVAILABLE'
    assert all(c['monitor_id'] is None for c in result['cursors'])
    reader.assert_not_called()


def test_browser_local_only_does_not_claim_screen_monitor():
    state,t,reader=make();state.sample()
    state.record_agent(None,adapter='CHROMIUM_CDP',local=(40,60))
    agent=state.snapshot()['cursors'][1]
    assert agent['coordinate_space']=='BROWSER_CSS_VIEWPORT'
    assert agent['local_position']==(40,60) and agent['monitor_id'] is None


def test_stale_samples_do_not_claim_current_monitor():
    state,t,reader=make();state.sample();t[0]+=5
    result=state.snapshot()
    assert result['status']=='UNAVAILABLE'
    assert result['cursors'][0]['status']=='STALE'


@pytest.mark.parametrize('text',['/cursores','/propriocepção','em qual monitor está meu mouse?','em qual monitor está cada cursor?'])
def test_read_only_diagnostic(text):
    assert diagnostic_intent(text)
    b=make_bridge();state,_,_=make();b._global_proprioception=state
    b._move_desktop_cursor=Mock(side_effect=AssertionError('no motor'))
    b._budgeted_conversation=Mock(side_effect=AssertionError('no LLM'))
    r=b._send_command_impl(text)
    assert r['status']=='OBSERVED' and not r['dispatched']
    assert 'DISPLAY2' in r['reply']
    b._move_desktop_cursor.assert_not_called()
    b._budgeted_conversation.assert_not_called()


def test_duplicate_final_receipt_preserves_last_observed_velocity():
    state,t,_=make();state.sample()
    state.record_agent((10,100),adapter='WINDOWS_VISUAL')
    t[0]+=.1;state.record_agent((30,100),adapter='WINDOWS_VISUAL')
    t[0]+=.001;state.record_agent((30,100),adapter='WINDOWS_VISUAL')
    assert state.snapshot()['cursors'][1]['velocity_px_s']==[200.,0.]


def test_snapshot_cannot_mutate_live_registry():
    state,t,_=make();state.sample()
    snapshot=state.snapshot()
    snapshot['monitors'].clear()
    snapshot['cursors'][0]['position']=(0,0)
    assert len(state.snapshot()['monitors'])==2
    assert state.snapshot()['cursors'][0]['position']==(-400,500)



def test_planner_body_hint_is_read_only_and_never_claims_visible_marker():
    state,t,reader=make()
    state.sample()
    state.record_agent((100,100),adapter='WINDOWS_VISUAL')
    before=reader.call_count
    r=state.planner_hint()
    assert r['agent_monitor_assignment_available']
    assert r['agent_status']=='LAST_OBSERVED'
    assert r['monitor_count']==2 and not r['marker_visibility_verified']
    assert 'position' not in repr(r) and 'hwnd' not in repr(r)
    assert reader.call_count==before
    state.record_agent(None,adapter='CHROMIUM_CDP',local=(40,60))
    r=state.planner_hint()
    assert r['agent_coordinate_space']=='BROWSER_CSS_VIEWPORT'
    assert not r['agent_monitor_assignment_available']
    assert not r['page_effect_verified'] and not r['action_authorized']
    t[0]+=5
    r=state.planner_hint()
    assert r['topology']=='UNAVAILABLE' and r['monitor_count'] is None
    assert r['human_status']=='STALE' and reader.call_count==before
