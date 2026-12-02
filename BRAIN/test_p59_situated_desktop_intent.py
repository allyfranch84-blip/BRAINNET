import json
import pytest
from situated_desktop_intent import (window_inventory,parse_goal,candidates,parse_control,prompt_goal)
from monitor_navigation import plan_point_path

def fixture():
    topology={'status':'OBSERVED','monitors':[{'id':'DISPLAY1','rect':(0,0,1920,1080),'primary':True},{'id':'DISPLAY2','rect':(1920,0,3520,900),'primary':False}]}
    snapshot={'channels':{'windows':{'status':'OBSERVED'}},'windows':[
        {'app':'ChatGPT.exe','hwnd':10,'pid':20,'started':100.,'rect':(0,0,1920,1048),'minimized':False,'owned':False},
        {'app':'ChatGPT.exe','hwnd':11,'pid':20,'started':100.,'rect':(1920,0,3520,868),'minimized':False,'owned':False}]}
    return window_inventory(snapshot,topology)

def goal(window='w0',monitor='m0',action='focus_field',target='barra de chat'):
    return json.dumps({'action':action,'window':window,'monitor':monitor,'target':target})

def test_observed_window_not_open_application():
    windows,monitors=fixture()
    text='no chat gpt aberto no monitor 1 vá até a barra de chat e clique nela'
    plan=parse_goal(goal(),text,windows,monitors)
    assert plan['action']=='focus_field' and windows[plan['window']]['hwnd']==10
    assert parse_goal(goal(window='w1'),text,windows,monitors) is None
    assert parse_goal(goal(window='w99'),text,windows,monitors) is None
    assert 'ChatGPT.exe' in prompt_goal(text,windows,monitors,[],False)

@pytest.mark.parametrize('action',['conversation','no_action','unsupported','web','legacy'])
def test_non_target_intents_cannot_carry_a_hidden_action(action):
    w,m=fixture()
    assert parse_goal(goal(action=action),'qualquer coisa',w,m) is None
    assert parse_goal(goal('','',action,''),'qualquer coisa',w,m)['action']==action

def test_controls_are_bound_to_observed_process_and_monitor():
    w,m=fixture();row={'process_id':20,'is_enabled':True,'is_offscreen':False,'control_type':'EditControl','runtime_id':(1,2),'rect':(500,900,1500,990),'name':'Mensagem'}
    rows=[row,{**row,'runtime_id':(1,3),'process_id':99},{**row,'runtime_id':(1,4),'rect':(2100,500,2200,550)},{**row,'runtime_id':(1,5),'control_type':'ButtonControl'}]
    controls=candidates(rows,w['w0'],m,'m0','focus_field')
    assert len(controls)==1 and controls['c0']['point']==(999,944)
    assert parse_control('{"control":"c0"}',controls)==controls['c0']
    assert parse_control('{"control":"c99"}',controls) is None
    assert parse_control('{"control":"c0","x":12}',controls) is None

def test_target_path_crosses_monitors_without_assuming_resolution():
    _,m=fixture()
    path,target=plan_point_path(list(m.values()),(2720,450),(999,944))
    assert path[0]==(2720,450) and path[-1]==(999,944)
    assert target['id']=='DISPLAY1'

def test_disconnected_or_outside_target_fails():
    _,m=fixture()
    with pytest.raises(ValueError):plan_point_path(list(m.values()),(2720,450),(9000,944))
