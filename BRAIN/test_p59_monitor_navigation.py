from unittest.mock import Mock
import pytest
from monitor_navigation import monitor_move_intent,monitor_number,plan_monitor_path
from global_proprioception import normalize_monitors
from visual_representation import proprioceptive_monitor_visual
from test_p59_global_proprioception import make
from test_v97r22_production import make_bridge

@pytest.mark.parametrize('text',['mova  seu mouse para o monitor 2','mova seu mouse para  monitor 2','leve o cursor virtual para a tela 2'])
def test_move_intent_not_inspection(text):
    assert monitor_move_intent(text)==2
    b=make_bridge()
    b._move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED','reply':'ok'})
    b._budgeted_conversation=Mock(side_effect=AssertionError('no model'))
    assert b._send_command_impl(text)['status']=='EFFECT_VERIFIED'
    b._move_desktop_cursor.assert_called_once_with('monitor',2)

def test_device_number_not_list_index():
    assert monitor_number(r'\\.\DISPLAY12')==12
    assert monitor_number('DISPLAY2')==2
    assert monitor_move_intent('mova seu mouse para o monitor principal')=='principal'
    assert monitor_move_intent('não mova seu mouse para o monitor 2') is None
    assert monitor_move_intent('o que tem no monitor 2?') is None

def monitors(*rects):
    return normalize_monitors([{'device':f'DISPLAY{n}','monitor_rect':r} for n,r in rects])

def test_user_geometry_cross_monitor_and_return():
    rows=monitors((1,(0,0,1920,1080)),(2,(1920,0,3520,900)))
    points,target=plan_monitor_path(rows,(960,640),2)
    assert points[0]==(960,640) and points[-1]==(2720,450) and target['id']=='DISPLAY2'
    assert (1919,450) in points and (1920,450) in points
    points,target=plan_monitor_path(rows,points[-1],1)
    assert points[-1]==(960,540)

def test_layout_vertical_negative_and_nonconsecutive_ids():
    rows=monitors((4,(0,0,800,600)),(8,(-200,-700,600,0)),(11,(-1000,-700,-200,0)))
    points,target=plan_monitor_path(rows,(400,300),11)
    assert points[-1]==(-600,-350) and target['id']=='DISPLAY11'
    with pytest.raises(ValueError):plan_monitor_path(rows,(400,300),2)

def test_disconnected_gap_is_not_crossed():
    rows=monitors((1,(0,0,800,600)),(2,(900,0,1700,600)))
    with pytest.raises(ValueError):plan_monitor_path(rows,(400,300),2)

def test_map_same_topology_with_both_cursor_identities_and_no_window_sensor():
    state,_,_=make();state.sample();state.record_agent((400,600),adapter='WINDOWS_VISUAL')
    spec=proprioceptive_monitor_visual(state.snapshot(),{})
    assert spec['monitors'][1]['rect']==[-1280,100,0,1124]
    assert spec['monitors'][1]['label']=='Monitor 2'
    assert spec['inventory_state']=='UNAVAILABLE'
    assert [c['id'] for c in spec['cursors']]==['human_0','agent_0']

def test_map_route_without_perceptual_present():
    b=make_bridge();state,_,_=make();b._global_proprioception=state
    r=b._send_command_impl('/visual monitores')
    assert r['visual']['type']=='monitor_layout'
    assert len(r['visual']['monitors'])==2 and not r['dispatched']
