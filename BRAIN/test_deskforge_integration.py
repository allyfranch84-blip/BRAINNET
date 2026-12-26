import time
from unittest.mock import Mock
import pytest
from PIL import Image

from desktop_visual_grounding import (deskforge_point,deskforge_query,
    deskforge_task,locate_deskforge)
from monitor_navigation import plan_point_path

WINDOW={'app':'Editor.exe','hwnd':10,'pid':20,'rect':(-1200,0,0,900)}
MONITORS={'m0':{'rect':(-1600,0,0,900)},'m1':{'rect':(0,0,1920,1080)}}
PLAN={'action':'move_to_control','target':'onde escrevo a mensagem',
      'target_role':'text_entry','target_concept':'message_composer','monitor':''}

def budget():
    return Mock(deadline_monotonic=time.monotonic()+60)

def capture(box):
    return Image.new('RGB',(box[2]-box[0],box[3]-box[1]),'white')

def test_point_matches_user_verified_format_and_negative_monitor():
    assert deskforge_point('pyautogui.click(0.4613, 0.9833)',(0,0,1920,1080))['point']==(886,1062)
    assert deskforge_point('pyautogui.click(x=0.5000, y=0.5000)',WINDOW['rect'])['point']==(-600,450)
    assert deskforge_point('pyautogui.click(1.0000, 1.0000)',WINDOW['rect'])['point']==(-1,899)

@pytest.mark.parametrize('raw',['pyautogui.click(461, 981)','pyautogui.click(0.4613, 9.8330)',
    'pyautogui.click(0.50, 0.50)','pyautogui.click(0.4613, 0.9833); print(1)',
    'pyautogui.write("password")','computer.terminate(status="success")',
    'Click the start button','pyautogui.click(-0.1000, 0.4000)'])
def test_reject_malformed_or_other_action(raw):
    assert deskforge_point(raw,WINDOW['rect']) is None

def test_native_model_request_is_one_current_image_and_abstract_target():
    transport=Mock(side_effect=[{'data':[{'id':'A:/Modelos/DeskForge/DeskForge-Q4_K_M.gguf'}]},
        [{'id':0,'is_processing':False}],
        {'choices':[{'finish_reason':'stop','message':{'content':'pyautogui.click(0.5000, 0.5000)'}}],
         'usage':{'prompt_tokens':1040,'completion_tokens':24}}])
    text,usage=deskforge_query(capture(WINDOW['rect']),PLAN,10,transport=transport)
    assert text.startswith('pyautogui.click') and usage['completion_tokens']==24
    method,path,payload,timeout=transport.call_args.args
    assert (method,path)==('POST','/v1/chat/completions')
    assert len(payload['messages'])==2 and payload['max_tokens']==64
    messages=payload['messages'][1]['content']
    assert messages[0]['image_url']['url'].startswith('data:image/png;base64,')
    assert 'compose a message' in messages[1]['text'] and PLAN['target'] in messages[1]['text']
    assert 'search button' in deskforge_task({**PLAN,'target_concept':'search_query'})
    assert 'submit button' in deskforge_task({**PLAN,'target_concept':'form_field'})

def test_wrong_server_model_never_sends_image():
    transport=Mock(return_value={'data':[{'id':'qwen'}]})
    with pytest.raises(ValueError):deskforge_query(capture(WINDOW['rect']),PLAN,10,transport=transport)
    assert transport.call_count==1

def test_grounding_guard_and_budget_receipt():
    b=budget();query=Mock(return_value=('pyautogui.click(0.5000, 0.5000)',
                                        {'prompt_tokens':1040,'completion_tokens':24}))
    r=locate_deskforge(WINDOW,MONITORS,PLAN,b,capture=capture,owner=lambda *_:True,
                       valid=lambda _:True,query=query,memory_check=lambda:4*1024**3)
    assert r['status']=='VISUAL_CANDIDATE' and r['point']==(-600,450) and r['point_only']
    assert not r['semantic_verified'] and r['pixel_stability_verified']
    b.reserve.assert_called_once_with('visual')
    b.begin_inference.assert_called_once_with(estimated_tokens=64)
    b.finish_inference.assert_called_once_with(b.begin_inference.return_value,
                                              reported_tokens=24,reported_input_tokens=1040)
    assert query.call_count==1

def test_pressure_and_stale_pixels_never_admit_target():
    cap=Mock(side_effect=capture);query=Mock()
    r=locate_deskforge(WINDOW,MONITORS,PLAN,budget(),capture=cap,owner=lambda *_:True,
                       valid=lambda _:True,query=query,memory_check=lambda:2*1024**3)
    assert r['status']=='VISUAL_RESOURCE_PRESSURE'
    cap.assert_not_called();query.assert_not_called()
    r=locate_deskforge(WINDOW,MONITORS,PLAN,budget(),capture=cap,owner=lambda *_:False,
                       valid=lambda _:True,query=query,memory_check=lambda:4*1024**3)
    cap.assert_not_called();query.assert_not_called()
    assert r['status']=='VISUAL_WINDOW_OCCLUDED_OR_CHANGED'
    cap=Mock(side_effect=[capture(WINDOW['rect']),Image.new('RGB',(9,9),'black')])
    r=locate_deskforge(WINDOW,MONITORS,PLAN,budget(),capture=cap,owner=lambda *_:True,
        valid=lambda _:True,query=lambda *_:('pyautogui.click(0.5000, 0.5000)',{}),memory_check=lambda:4*1024**3)
    assert r['status']=='VISUAL_TARGET_CHANGED'

def test_observed_shape_actually_changes_route_without_old_coordinates():
    monitors=[{'id':'DISPLAY1','rect':(0,0,1000,700),'primary':True}]
    demo=((-200,0),(-150,12),(-100,20),(-50,8),(0,0))
    plain,_=plan_point_path(monitors,(200,300),(400,300))
    receipt={}
    learned,_=plan_point_path(monitors,(200,300),(400,300),examples=(demo,),motion_receipt=receipt)
    assert receipt['profile']=='qfhrr_observed_shape'
    assert learned!=plain and learned[0]==plain[0] and learned[-1]==plain[-1]
    assert max(p[1] for p in learned)>300
    # A learned curve going off screen must be discarded.
    edge={}
    result,_=plan_point_path(monitors,(200,695),(400,695),examples=(demo,),motion_receipt=edge)
    assert edge['profile']=='minimum_jerk' and all(y==695 for _,y in result)

def test_bridge_routes_specialist_without_generic_model_or_unverified_click(monkeypatch):
    import desktop_visual_grounding as visual
    # Execute the real bridge method in isolation; the Win32 kernel cannot
    # be imported on the Linux test host. No native actions are performed.
    import ast, logging, os
    from pathlib import Path
    from types import SimpleNamespace
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_visual_desktop_target')
    ns={'os':os,'logger':logging.getLogger('test_deskforge')}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'BRAINNET.py','exec'),ns)
    Bridge=type('Bridge',(),{'_visual_desktop_target':ns['_visual_desktop_target']})
    b=Bridge()
    b._kernel=SimpleNamespace()
    monkeypatch.delenv('BRAINNET_DESKFORGE',raising=False)
    monkeypatch.setattr(visual,'_deskforge_http',Mock(
        return_value={'data':[{'id':'DeskForge-Q4_K_M'}]}))
    generic=Mock(side_effect=AssertionError('no generic inference'))
    monkeypatch.setattr(visual,'locate',generic)
    r={'status':'VISUAL_CANDIDATE','point':(-600,450),'box':(-604,446,-595,455),
       'point_only':True,'concept':'other'}
    monkeypatch.setattr(visual,'locate_deskforge',Mock(return_value=r))
    monkeypatch.setattr(visual,'revalidate',Mock(return_value=True))
    monkeypatch.setattr(visual,'bind_native_field',Mock(return_value=None))
    b._move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED',
        'own_cursor':{'window_position_verified':True,'physical_input_dispatched':False,'after':r['point']}})
    result=b._visual_desktop_target(WINDOW,MONITORS,
                      {**PLAN,'target_role':'button','target_concept':'','action':'interact_control'},{},budget())
    assert result['status']=='GOAL_UNVERIFIED' and not result['dispatched']
    assert result['situated_goal']['visual_model']=='DeskForge-Qwen3.5-4B'
    assert result['situated_goal']['pixel_witness']==r['box'] and 'visual_box' not in result['situated_goal']
    b._move_desktop_cursor.assert_called_once_with('point',(-600,450))
    generic.assert_not_called()


def test_primary_auto_selects_only_available_local_deskforge(monkeypatch):
    from desktop_visual_grounding import deskforge_enabled
    monkeypatch.delenv('BRAINNET_DESKFORGE',raising=False)
    transport=Mock(return_value={'data':[{'id':'DeskForge-Q4_K_M'}]})
    assert deskforge_enabled(transport=transport)
    transport.assert_called_once_with('GET','/v1/models',None,1.0)
    for catalog in ({'data':[{'id':'qwen3.5'}]}, {'data':[]},
                    {'data':[{'id':'deskforge1'},{'id':'deskforge2'}]}, {}, None):
        assert not deskforge_enabled(transport=Mock(return_value=catalog))
    assert not deskforge_enabled(transport=Mock(side_effect=TimeoutError('offline')))

def test_primary_explicit_override_does_not_probe(monkeypatch):
    from desktop_visual_grounding import deskforge_enabled
    transport=Mock(side_effect=AssertionError('no preflight'))
    monkeypatch.setenv('BRAINNET_DESKFORGE','0')
    assert not deskforge_enabled(transport=transport)
    monkeypatch.setenv('BRAINNET_DESKFORGE','1')
    assert deskforge_enabled(transport=transport)
    transport.assert_not_called()

def test_busy_remote_slot_does_not_send_another_image():
    transport=Mock(side_effect=[{'data':[{'id':'deskforge'}]},
                                [{'id':0,'is_processing':True}]])
    with pytest.raises(ValueError,match='DESKFORGE_SLOT_BUSY'):
        deskforge_query(capture(WINDOW['rect']),PLAN,10,transport=transport)
    assert [c.args[0] for c in transport.call_args_list]==['GET','GET']

def test_busy_local_flight_does_not_capture_or_reserve(monkeypatch):
    import desktop_visual_grounding as visual
    b=budget();cap=Mock();query=Mock()
    assert visual._DESKFORGE_FLIGHT.acquire(blocking=False)
    try:
        r=locate_deskforge(WINDOW,MONITORS,PLAN,b,capture=cap,owner=lambda *_:True,
                           valid=lambda _:True,query=query,memory_check=lambda:4*1024**3)
    finally:visual._DESKFORGE_FLIGHT.release()
    assert r['status']=='VISUAL_BUSY'
    cap.assert_not_called();query.assert_not_called();b.reserve.assert_not_called()

def test_flight_released_after_failed_inference():
    import desktop_visual_grounding as visual
    r=locate_deskforge(WINDOW,MONITORS,PLAN,budget(),capture=capture,owner=lambda *_:True,
                       valid=lambda _:True,query=Mock(side_effect=TimeoutError()),
                       memory_check=lambda:4*1024**3)
    assert r['status']=='VISUAL_UNAVAILABLE'
    assert visual._DESKFORGE_FLIGHT.acquire(blocking=False)
    visual._DESKFORGE_FLIGHT.release()
