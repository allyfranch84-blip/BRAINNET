"""User-reported regression fixtures. No native input, capture or GPU on CI."""
import ast
import time
import threading
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PIL import Image

from own_cursor import direct_motion,own_cursor_intent
from system_intent import start_menu_open_request,execute_start_menu
from conversation_policy import choose_intent_model,choose_model
from visual_attention import screen_scene_request,observe_screen_scene
from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,current_task_budget
from inference_supervisor import InferenceSupervisor

def task():
    return SharedTaskBudget('fixture','FAST',time.monotonic()+100,threading.Event(),ExecutionLimits(8,8,3,1600))

@pytest.mark.parametrize('text', ['mova o mosue em qualquer direção','mova o mouse em qualquer direção','mova o cursor em qualquer direção'])
def test_reported_motion_routes_without_model(text):
    assert direct_motion(text)=={'gesture':'any','distance':None,'scope':'auto'}
    assert own_cursor_intent(text)['gesture']=='any'

@pytest.mark.parametrize('text',['não mova o mosue em qualquer direção','mova meu mosue em qualquer direção',
                                 'mova o mosue físico em qualquer direção','mova o mosue e clique','o que é mosue?'])
def test_typo_does_not_acquire_other_authority(text):
    assert direct_motion(text) is None

@pytest.mark.parametrize('text',['abra o menu iniciar','Abra o menu Iniciar do Windows.','abra o start menu'])
def test_start_surface_not_application_or_web(text):
    assert start_menu_open_request(text)

@pytest.mark.parametrize('text',['não abra o menu iniciar','abra Paint pelo menu iniciar','abra o menu iniciar e digite Paint',
                                'como abrir o menu iniciar?','abra o menu de configurações','pesquise menu iniciar'])
def test_start_does_not_consume_other_actions(text):
    assert not start_menu_open_request(text)

def test_start_open_once_with_observed_effect():
    key=Mock();authorize=Mock()
    r=execute_start_menu(is_open=Mock(side_effect=[False,False,True]),press_start=key,
                        check_active=lambda:None,authorize=authorize,suspend_focus=Mock())
    assert r['status']=='EFFECT_VERIFIED' and r['goal_verified'] and r['dispatched']
    key.assert_called_once()
    r=execute_start_menu(is_open=lambda:True,press_start=key,check_active=lambda:None,
                         authorize=authorize,suspend_focus=Mock())
    assert r['status']=='EFFECT_VERIFIED' and not r['dispatched']
    assert key.call_count==1

def test_start_unknown_or_unverified_never_retries():
    key=Mock();t=[0.]
    def sleep(x):t[0]+=x
    base=dict(press_start=key,check_active=lambda:None,authorize=lambda x:None,suspend_focus=Mock(),
              clock=lambda:t[0],sleep=sleep)
    assert execute_start_menu(is_open=lambda:None,**base)['status']=='TARGET_REQUIRED'
    key.assert_not_called()
    r=execute_start_menu(is_open=lambda:False,**base)
    assert r['status']=='GOAL_UNVERIFIED' and not r['goal_verified']
    key.assert_called_once()

@pytest.mark.parametrize('text,number',[('o que tá na tela?',None),('oq ta na tela',None),('o q ta no monitor 1',1),
                                       ('o que está no monitor 1?',1),('o que você tá vendo na tela?',None)])
def test_colloquial_visual_scope(text,number):
    assert screen_scene_request(text)=={'number':number}

@pytest.mark.parametrize('text',['o que tá escrito na tela','abra o que tá na tela','não diga o que tá na tela'])
def test_colloquial_does_not_confuse_other_tasks(text):
    assert screen_scene_request(text) is None

def test_compact_model_preferred_only_if_installed_and_generating():
    rows={'brainnet-qwen35:4b-q4':'VISION_TEXT','qwen3.5-08b-64k:latest':'VISION_TEXT','brainnet-qwen3:0.6b-q8':'TEXT_GENERATION'}
    assert choose_intent_model(rows,None)=='qwen3.5-08b-64k:latest'
    assert choose_model(rows,'FAST',None)=='qwen3.5-08b-64k:latest'
    assert choose_intent_model({**rows,'qwen3.5-08b-64k:latest':'NO_COMPLETION'},None)=='brainnet-qwen3:0.6b-q8'

def test_these_receipts_are_routed_before_generic_deliberation():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_send_command_observed')
    src=ast.unparse(fn)
    assert src.index('self._route_own_cursor(motion_intent)')<src.index('result = deliberate(self, text,')
    assert src.index('self._run_native_semantic_plan(text, task_budget)')<src.index('result = deliberate(self, text,')
    assert 'self._open_native_start_menu(task_budget)' not in src
    assert src.index('result = observe_screen_scene(self._kernel, scene_query')<src.index('result = deliberate(self, text,')
    assert "'operational_route'" in src

def tiny_row(name='qwen3.5-08b-64k:latest'):
    return {'name':name,'size':1024**3,'details':{'parameter_size':'752M'}}

def test_pressure_uses_only_verified_resident_vision_model(monkeypatch):
    monkeypatch.setenv('BRAINNET_INFERENCE_BACKEND','ollama')
    monkeypatch.setattr('inference_supervisor.psutil.virtual_memory',lambda:SimpleNamespace(available=6*1024**3))
    s=InferenceSupervisor();b=task();name=tiny_row()['name']
    s._json=Mock(side_effect=[
        {'models':[tiny_row(),{'name':'qwen3.5:4b','size':3*1024**3,'details':{'parameter_size':'4B'}}]},
        {'models':[{**tiny_row(),'size_vram':1024**3,'context_length':65536}]},
        {'capabilities':['vision','completion']}
    ])
    assert s.tiny_visual_fallback(b)=={'model':name,'context_tokens':65536,'resident':True}
    assert s._json.call_args.args==('/api/show',{'model':name})
    s._json=Mock(side_effect=[{'models':[tiny_row()]},{'models':[{'name':name,'size_vram':1024**3,'context_length':4096}]},{'capabilities':['completion']}])
    assert s.tiny_visual_fallback(b) is None

def test_actual_scene_routes_ram_failure_to_tiny_with_exact_model_not_default(monkeypatch):
    import visual_frame_description as vf
    from adaptive_resource_controller import current_task_budget
    monkeypatch.setenv('BRAINNET_DESKFORGE','1')
    display={'number':1,'left':0,'top':0,'width':320,'height':180}
    s=SimpleNamespace(endpoint='http://127.0.0.1:11435',deskforge_reason='RAM_DURING_START',
        ensure_deskforge=Mock(return_value='VISUAL_RESOURCE_PRESSURE'),deskforge_touch=Mock(),
        tiny_visual_fallback=Mock(return_value={'model':'qwen3.5:0.8b','context_tokens':4096,'resident':True}))
    k=SimpleNamespace(deskforge_supervisor=s,visual_attention=SimpleNamespace(allow_capture=True),vision=Mock())
    local=Mock(return_value={'status':'VISUAL_HYPOTHESIS','description':'Uma janela de conversa.','model':'qwen3.5:0.8b'})
    monkeypatch.setattr(vf,'describe_frame',local)
    monkeypatch.setitem(sys.modules,'vision_eye',SimpleNamespace(OLLAMA_CHAT_URL='http://127.0.0.1:11435/api/chat'))
    token=current_task_budget.set(task())
    try:r=observe_screen_scene(k,{'number':1},displays=lambda:[display],capture=lambda _:Image.new('RGB',(320,180)),
                               memory_check=lambda:6*1024**3,native_summary=lambda *_:'Native')
    finally:current_task_budget.reset(token)
    assert r['status']=='VISUAL_HYPOTHESIS' and 'qwen3.5:0.8b' in r['reply']
    assert local.call_args.kwargs['model']=='qwen3.5:0.8b' and local.call_args.kwargs['small_context']==4096

def test_tiny_transport_uses_explicit_context_model(monkeypatch):
    from visual_frame_description import describe_frame
    v=Mock();v._consultar_visual_json.return_value={'description':'Uma janela de conversa.'}
    out=describe_frame(v,Image.new('RGB',(320,180)),task(),endpoint='http://127.0.0.1:11435/api/chat',model='qwen3.5:0.8b',
       valid=lambda:True,inventory=lambda **k:{'status':'MODEL_PRESENT'},small_context=65536)
    assert out['status']=='VISUAL_HYPOTHESIS'
    assert v._consultar_visual_json.call_args.kwargs['model_override']=='qwen3.5:0.8b'
    assert v._consultar_visual_json.call_args.kwargs['context_override']==65536


def test_intent_recovery_prefers_distinct_small_model_not_4b_or_same_alias():
    from conversation_policy import choose_intent_recovery_model
    models={'qwen3.5:0.8b':'VISION_TEXT','qwen3.5-08b-64k:latest':'VISION_TEXT',
            'qwen3:0.6b':'TEXT_GENERATION','brainnet-qwen35:4b-q4':'VISION_TEXT'}
    assert choose_intent_recovery_model(models,'qwen3.5:0.8b','qwen3.5:0.8b')=='qwen3:0.6b'
    del models['qwen3:0.6b']
    assert choose_intent_recovery_model(models,'qwen3.5:0.8b','qwen3.5:0.8b')=='qwen3.5:0.8b'


@pytest.mark.parametrize('text',[
    'clique no botão para abrir o menu iniciar','clique para abrir o menu iniciar',
    'Por favor, clicar no botão do menu Iniciar do Windows!','clique no botão Iniciar do Windows',
    'clica em menu iniciar','clique no start menu'])
def test_start_click_goal_resolves_method_and_target(text):
    from system_intent import start_menu_goal
    from system_intent import native_surface_candidate
    assert start_menu_goal(text)=='invoke'
    assert native_surface_candidate(text)


@pytest.mark.parametrize('text',[
    'não clique no botão para abrir o menu iniciar','clique no botão iniciar',
    'como clicar no botão iniciar?','clique para abrir o menu iniciar e pesquise Paint',
    'clique no botão para fechar o menu iniciar','clique no botão de um aplicativo e abra o menu iniciar'])
def test_start_click_does_not_substitute_ambiguous_or_other_goals(text):
    from system_intent import start_menu_goal
    assert start_menu_goal(text) is None


def test_start_button_identity_must_be_unique_visible_and_owned():
    from system_intent import start_button_candidate
    row={'process_id':42,'control_type':'ButtonControl','is_enabled':True,'is_offscreen':False,
         'is_password':False,'runtime_id':[1,2],'automation_id':'id','name':'Iniciar','rect':[450,1050,490,1080]}
    rect=(0,1040,1920,1080)
    assert start_button_candidate([row],42,rect)==((1,2),'id','iniciar',(450,1050,490,1080))
    for change in ({'process_id':43},{'name':'Pesquisar'},{'is_offscreen':True},{'is_enabled':False},{'rect':[0,0,30,30]}):
        assert start_button_candidate([{**row,**change}],42,rect) is None
    assert start_button_candidate([row,{**row,'runtime_id':[9]}],42,rect) is None


def test_click_dispatch_once_and_no_keyboard_fallback():
    activate=Mock(return_value='invoked');auth=Mock()
    kwargs=dict(press_start=activate,check_active=lambda:None,authorize=auth,suspend_focus=Mock(),activation='invoke')
    r=execute_start_menu(is_open=Mock(side_effect=[False,False,True]),**kwargs)
    assert r['goal_verified'] and r['dispatched'] and 'UIA' in r['reply']
    activate.assert_called_once()
    assert all(c.args==('UIA_BUTTON_INVOKE',) for c in auth.call_args_list)
    activate.reset_mock();activate.return_value=None
    r=execute_start_menu(is_open=lambda:False,**kwargs)
    assert r['status']=='TARGET_REQUIRED' and not r['dispatched']
    activate.assert_called_once()
    activate.reset_mock()
    r=execute_start_menu(is_open=lambda:True,**kwargs)
    assert r['goal_verified'] and not r['dispatched']
    activate.assert_not_called()


def test_native_start_adapter_uses_current_taskbar_button_only(monkeypatch):
    import contextlib
    import system_intent
    import desktop_own_cursor
    import visual_attention
    import psutil
    from types import SimpleNamespace
    taskbar=(0,1040,1920,1080)
    row={'process_id':42,'control_type':'ButtonControl','is_enabled':True,'is_offscreen':False,
         'is_password':False,'runtime_id':[1,2],'automation_id':'start','name':'Iniciar','rect':[450,1050,490,1080]}
    pattern=Mock();pattern.pattern=True
    node=Mock();node.GetInvokePattern.return_value=pattern
    expected=((99,42,7.,'explorer.exe',''),(1,2),'start','Iniciar',(450,1050,490,1080))
    win=SimpleNamespace(FindWindow=lambda *_:99,IsWindowVisible=lambda _:True,GetWindowRect=lambda _:taskbar)
    monkeypatch.setitem(sys.modules,'win32gui',win)
    monkeypatch.setitem(sys.modules,'win32process',SimpleNamespace(GetWindowThreadProcessId=lambda _:(1,42)))
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=contextlib.nullcontext))
    monkeypatch.setattr(psutil,'Process',lambda _:SimpleNamespace(name=lambda:'explorer.exe',create_time=lambda:7.))
    monkeypatch.setattr(visual_attention,'preview_displays',lambda:[{'left':0,'top':0,'width':1920,'height':1080}])
    hit=Mock(return_value=(expected,node))
    monkeypatch.setattr(desktop_own_cursor,'_button_at',hit)
    import execution_authority
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda _:None)
    bridge=SimpleNamespace(_kernel=SimpleNamespace(eye=SimpleNamespace(scan_uia_properties=lambda *a,**kw:[row])))
    assert system_intent.invoke_start_button(bridge,task(),lambda:False,Mock())=='invoked'
    assert hit.call_count==2
    pattern.Invoke.assert_called_once_with(waitTime=0)
    pattern.Invoke.reset_mock()
    hit.side_effect=[(expected,node),(None,None)]
    assert system_intent.invoke_start_button(bridge,task(),lambda:False,Mock()) is None
    pattern.Invoke.assert_not_called()


def test_cpu_intent_priority_is_explicit_and_bounded():
    from conversation_policy import cpu_intent_catalog,cpu_intent_profile,choose_intent_model
    models={'qwen3.5:0.8b':'VISION_TEXT','brainnet-qwen3:0.6b-q8':'TEXT_GENERATION'}
    assert choose_intent_model(models,None)=='qwen3.5:0.8b'
    assert choose_intent_model(models,None,prefer_cpu=True)=='brainnet-qwen3:0.6b-q8'
    row={'name':'brainnet-qwen3:0.6b-q8','size':800*1024**2}
    assert cpu_intent_catalog([row])==row['name']
    assert cpu_intent_catalog([{**row,'remote_host':'remote'}]) is None
    assert cpu_intent_profile(row['name'],3*1024**3,16) is None
    assert cpu_intent_profile(row['name'],6*1024**3,16)['num_thread']==8


def test_compound_native_system_plan_requires_each_effect():
    from system_intent import system_sequence,execute_system_sequence
    plan=system_sequence('abra o menu iniciar e clique em configurações')
    assert plan['steps']==[{'capability':'open_start_menu','activation':'hotkey'}, {'capability':'open_settings_from_start','activation':'invoke'}]
    run=Mock(return_value={'status':'GOAL_UNVERIFIED','goal_verified':False,'dispatched':True,'reply':'incerto'})
    r=execute_system_sequence(plan,run,lambda:None)
    assert r['status']=='GOAL_UNVERIFIED' and not r['goal_verified'] and run.call_count==1
    run=Mock(return_value={'status':'EFFECT_VERIFIED','goal_verified':True,'dispatched':True,'reply':'confirmado'})
    r=execute_system_sequence(plan,run,lambda:None)
    assert r['goal_verified'] and run.call_count==2
    for text in ('não abra o menu iniciar e clique em configurações','abra o menu iniciar e clique em configurações e apague arquivos','abra o menu iniciar e digite Paint'):
        assert system_sequence(text) is None


@pytest.fixture
def start_sensor(monkeypatch):
    """Run the real observation code against simulated Windows API receipts."""
    import ctypes
    from ctypes import wintypes
    import runpy
    user=Mock();kernel=Mock();dwm=Mock()
    rows={}
    foreground=[20]
    hits=[0]
    user.GetForegroundWindow.side_effect=lambda:foreground[0]
    user.EnumWindows.side_effect=lambda cb,_:all(cb(h,0) for h in rows)
    user.GetAncestor.side_effect=lambda h,_:100 if h==101 else h
    user.IsWindowVisible.side_effect=lambda h:rows[h].get('visible',True)
    user.IsIconic.side_effect=lambda h:rows[h].get('iconic',False)
    user.GetWindowThreadProcessId.side_effect=lambda h,p:setattr(p._obj,'value',h) or 1
    kernel.OpenProcess.side_effect=lambda *a:a[-1]
    def process_name(h,_flags,buf,size):
        buf.value=rows[h]['name'];return True
    kernel.QueryFullProcessImageNameW.side_effect=process_name
    def window_class(h,buf,_n):
        buf.value=rows[h].get('class','UnknownModernShellClass');return len(buf.value)
    user.GetClassNameW.side_effect=window_class
    def rect(h,p):
        p._obj.left,p._obj.top,p._obj.right,p._obj.bottom=rows[h].get('rect',(-1400,40,-700,700))
        return True
    user.GetWindowRect.side_effect=rect
    def compositor(h,_attr,p,_size):
        p._obj.value=rows[h].get('cloaked',0);return rows[h].get('hr',0)
    dwm.DwmGetWindowAttribute.side_effect=compositor
    user.MonitorFromPoint.return_value=1
    user.WindowFromPoint.side_effect=lambda point: hits[0]
    monkeypatch.setattr(ctypes,'WinDLL',lambda name,**k: {'user32':user,'kernel32':kernel,'dwmapi':dwm}[name],raising=False)
    monkeypatch.setattr(ctypes,'WINFUNCTYPE',lambda *a:lambda cb:cb,raising=False)
    ctx=runpy.run_path(str(Path(__file__).with_name('context_capture.py')))['ContextCapture']()
    rows[20]={'name':'other.exe'}
    return ctx,rows,foreground,hits

def test_start_real_sensor_accepts_modern_class_and_child_hit_on_other_monitor(start_sensor):
    ctx,rows,fg,hits=start_sensor
    assert ctx.is_start_menu_open() is False
    rows[100]={'name':'startmenuexperiencehost.exe'}
    fg[0]=101;hits[0]=101
    result=ctx.observe_start_menu()
    assert result['state']=='OPEN' and result['hwnd']==100 and result['reason']=='HOST_DWM_HIT_TEST'
    assert result['candidates'][0]['hits']==5
    assert ctx.start_menu_window()==100
    # Not actual foreground: independent hit-test still confirms visible surface.
    fg[0]=20
    assert ctx.is_start_menu_open() is True

def test_start_sensor_rejects_hidden_cloaked_and_occluded_candidates(start_sensor):
    ctx,rows,fg,hits=start_sensor
    rows[100]={'name':'startmenuexperiencehost.exe','cloaked':1}
    hits[0]=101
    assert ctx.is_start_menu_open() is False
    rows[100]['cloaked']=0;hits[0]=20
    assert ctx.is_start_menu_open() is None
    rows[100]['hr']=-1
    assert ctx.is_start_menu_open() is None
    rows[100]['visible']=False
    assert ctx.is_start_menu_open() is False

def test_sequence_real_sensor_waits_for_visible_host_without_duplicate_input(start_sensor):
    from system_intent import system_sequence,execute_system_sequence
    ctx,rows,fg,hits=start_sensor
    marker=Mock()
    def press():
        marker()
        rows[100]={'name':'startmenuexperiencehost.exe'}
        fg[0]=101;hits[0]=101
    def run(step):
        if step['capability']=='open_start_menu':
            return execute_start_menu(is_open=ctx.is_start_menu_open,press_start=press,
                check_active=lambda:None,authorize=lambda _:None,suspend_focus=lambda _:None)
        assert ctx.start_menu_window()==100
        return {'status':'EFFECT_VERIFIED','goal_verified':True,'dispatched':True,'reply':'fixture Settings effect'}
    result=execute_system_sequence(system_sequence('abra o menu iniciar e clique em configurações'),run,lambda:None)
    assert result['goal_verified'] and len(result['sequence_results'])==2
    marker.assert_called_once()


def temporal_grid(value=0, *, second=False):
    import numpy as np
    a=np.zeros((36,64,3),dtype=np.uint8)
    if value:a[10:30,12:48]=value
    b=np.zeros_like(a)
    if second:b[4:20,5:25]=100
    return {(1,0,0,1920,1080):a,(2,1920,0,1600,900):b}


def test_temporal_stable_transition_and_return_are_not_semantic_evidence():
    from visual_attention import TemporalScreenTransition
    t=[0.];current=[temporal_grid()]
    observer=TemporalScreenTransition(lambda:current[0],clock=lambda:t[0])
    observer.begin()
    def sample(value,steps=3):
        current[0]=temporal_grid(value)
        for _ in range(steps):
            t[0]+=.15;observer.sample()
    sample(70)
    first=observer.receipt()
    assert first['status']=='ONE_STABLE_CHANGE' and first['stable_changes']==1
    assert len(first['regions'])==1 and first['regions'][0]['monitor']==1
    assert first['semantic_verified'] is False and first['action_authorized'] is False
    sample(0)
    result=observer.receipt()
    assert result['status']=='RETURNED_TO_BASELINE' and result['stable_changes']==2
    assert result['regions']==[]
    observer.close()
    assert observer.before is observer.last is observer.settled is observer.candidate is None


def test_animation_is_not_counted_as_multiple_settled_states():
    from visual_attention import TemporalScreenTransition
    t=[0.];current=[temporal_grid()]
    v=TemporalScreenTransition(lambda:current[0],clock=lambda:t[0]);v.begin()
    for value in (30,60,90,120,120,120):
        t[0]+=.15;current[0]=temporal_grid(value);v.sample()
    assert v.receipt()['stable_changes']==1
    assert v.receipt()['changed_samples']==4
    assert v.receipt()['status']=='ONE_STABLE_CHANGE'
    # One tiny moving cursor should not count as a second scene.
    current[0]=temporal_grid(120)
    current[0][(1,0,0,1920,1080)][0,0]=255
    t[0]+=.15;v.sample()
    assert v.receipt()['stable_changes']==1


def test_start_visual_observation_does_not_require_visible_named_host():
    from visual_attention import TemporalScreenTransition
    t=[0.];current=[temporal_grid()];key=Mock()
    def press():
        key();current[0]=temporal_grid(100)
    v=TemporalScreenTransition(lambda:current[0],clock=lambda:t[0])
    def sleep(x):t[0]+=x
    sense=Mock(return_value=False)
    r=execute_start_menu(is_open=sense,press_start=press,check_active=lambda:None,authorize=lambda _:None,
                         suspend_focus=lambda _:None,clock=lambda:t[0],sleep=sleep,visual=v)
    assert r['status']=='VISUAL_TRANSITION_OBSERVED' and r['visual_transition']['stable_changes']==1
    assert not r['goal_verified'] and r['dispatched']
    key.assert_called_once()
    assert sense.call_count==3  # pre-action twice, post-observation once


def test_two_temporal_changes_do_not_dispatch_next_action_blindly():
    from visual_attention import TemporalScreenTransition
    from system_intent import system_sequence,execute_system_sequence
    t=[0.];current=[temporal_grid()];key=Mock()
    def press():
        key();current[0]=temporal_grid(100)
    v=TemporalScreenTransition(lambda:current[0],clock=lambda:t[0])
    def sleep(x):
        t[0]+=x
        if t[0]>=1.0:current[0]=temporal_grid()
    r=execute_start_menu(is_open=lambda:False,press_start=press,check_active=lambda:None,authorize=lambda _:None,
                         suspend_focus=lambda _:None,clock=lambda:t[0],sleep=sleep,visual=v)
    assert r['status']=='VISUAL_EFFECT_UNCERTAIN'
    assert r['visual_transition']['status']=='RETURNED_TO_BASELINE'
    run=Mock(return_value=r)
    result=execute_system_sequence(system_sequence('abra o menu iniciar e clique em configurações'),run,lambda:None)
    assert run.call_count==1 and not result['goal_verified']
    key.assert_called_once()


def test_visual_transition_allows_scoped_target_search_but_not_learning():
    from system_intent import system_sequence,execute_system_sequence,settings_candidates
    plan=system_sequence('abra o menu iniciar e clique em configurações')
    run=Mock(side_effect=[
        {'status':'VISUAL_TRANSITION_OBSERVED','dispatched':True,'goal_verified':False,'reply':'mudou',
         'visual_transition':{'status':'ONE_STABLE_CHANGE'}},
        {'status':'TARGET_REQUIRED','dispatched':False,'goal_verified':False,'reply':'alvo ausente'}])
    r=execute_system_sequence(plan,run,lambda:None)
    assert run.call_count==2 and not r['goal_verified']
    assert 'Etapas restantes não executadas' not in r['reply']
    row={'process_id':42,'control_type':'ListItemControl','is_enabled':True,'is_offscreen':False,
         'is_password':False,'runtime_id':[1,2],'name':'Configurações','rect':[500,600,600,650]}
    assert len(settings_candidates([row],42,(0,0,1920,1080),(400,500,900,900)))==1
    assert not settings_candidates([row],42,(0,0,1920,1080),(0,0,200,200))
    assert not settings_candidates([row],43,(0,0,1920,1080))


def test_temporal_packet_and_model_feedback_are_compact_local_and_bound(monkeypatch):
    import json
    from system_intent import temporal_feedback_packet,temporal_feedback_decision
    result={'status':'VISUAL_TRANSITION_OBSERVED','goal_verified':False,'dispatched':True,
            'reply':'mudança','visual_transition':{'status':'ONE_STABLE_CHANGE','stable_changes':1,
            'samples':12,'changed_samples':3,'regions':[{'monitor':1,'rect':(20,30,300,400),'raw_image':'PRIVATE'}]}}
    packet=temporal_feedback_packet(result,'open_settings_from_start')
    assert packet['stable_changes']==1 and packet['next_goal']=='open_settings_from_start'
    assert 'PRIVATE' not in json.dumps(packet)
    assert temporal_feedback_decision('{"next":"inspect_next"}')=='inspect_next'
    for invalid in ('{"next":"click"}','{"next":"inspect_next","x":50}','[]','not json'):
        assert temporal_feedback_decision(invalid) is None
    # Exercise the real bridge entrypoint with a model double, not just formatting.
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_review_temporal_feedback')
    ns={'time':time,'json':json}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'bridge_feedback','exec'),ns)
    monkeypatch.setitem(sys.modules,'focus_isolation',SimpleNamespace(suspend_master_shell_focus=Mock()))
    model=Mock(return_value=SimpleNamespace(model='brainnet-qwen3:0.6b-q8',text='{"next":"inspect_next"}'))
    bridge=SimpleNamespace(_push_event=Mock(),_budgeted_conversation=model)
    ns['_review_temporal_feedback'](bridge,result,task(),'open_settings_from_start')
    model.assert_called_once()
    assert model.call_args.kwargs['vehicle_stage']=='temporal_feedback'
    assert '"stable_changes":1' in model.call_args.args[0]
    assert result['planner_feedback']['decision']=='inspect_next'
    assert result['goal_verified'] is False
    assert 'brainnet-qwen3:0.6b-q8' in result['reply']


@pytest.mark.parametrize('text,clauses',[
    ('abra o menu iniciar e clique em configuraçõe',('abra o menu iniciar','clique em configuraçõe')),
    ('mostre o menu iniciar; depois selecione as configurações',('mostre o menu iniciar','selecione as configurações')),
])
def test_model_plan_binds_typo_and_composition_without_phrase_dispatch(text,clauses):
    import json
    from system_intent import validate_native_plan,native_surface_candidate
    assert native_surface_candidate(text)
    proposal={'status':'execute','steps':[{'op':'open_start_menu','evidence':clauses[0]},
                                          {'op':'open_settings_from_start','evidence':clauses[1]}]}
    plan,code=validate_native_plan(json.dumps(proposal),text)
    assert code=='NATIVE_PLAN_VALIDATED'
    assert [s['capability'] for s in plan['steps']]==['open_start_menu','open_settings_from_start']
    if text.endswith('configuraçõe'):assert plan['bindings'][1]['label_match']=='ONE_EDIT_LABEL'
    proposal['steps'].pop()
    assert validate_native_plan(json.dumps(proposal),text)[0] is None  # omitted explicit step

def test_model_plan_cannot_invent_targets_negation_or_extra_commands():
    import json
    from system_intent import validate_native_plan
    proposal={'status':'execute','steps':[{'op':'open_start_menu','evidence':'abra o menu iniciar'},
                                          {'op':'open_settings_from_start','evidence':'clique em configurações'}]}
    raw=json.dumps(proposal)
    for text in ('não abra o menu iniciar e clique em configurações','como abrir o menu iniciar?',
                 'abra o menu iniciar e clique em configurações e apague arquivos','abra o menu iniciar e clique em Paint'):
        assert validate_native_plan(raw,text)[0] is None

def test_exact_phrase_invalid_model_never_dispatches_and_valid_typo_uses_model():
    import json
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_run_native_semantic_plan')
    ns={'time':time}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'native_plan_bridge','exec'),ns)
    model=Mock(return_value=SimpleNamespace(model='fixture',text='invalid',output_tokens=5,finish_reason='stop'))
    bridge=SimpleNamespace(_budgeted_conversation=model,_push_event=Mock(),
                           _run_system_sequence=Mock(return_value={'status':'EFFECT_VERIFIED','reply':'fixture','goal_verified':True}),
                           _open_native_start_menu=Mock())
    execute=ns['_run_native_semantic_plan']
    result=execute(bridge,'abra o menu iniciar e clique em configurações',task())
    assert not result['dispatched'] and model.call_count==2
    bridge._run_system_sequence.assert_not_called();bridge._open_native_start_menu.assert_not_called()
    model.reset_mock()
    model.return_value=SimpleNamespace(model='fixture',text=json.dumps({'status':'execute','steps':[
        {'op':'open_start_menu','evidence':'abra o menu iniciar'},
        {'op':'open_settings_from_start','evidence':'clique em configuraçõe'}]}),output_tokens=50,finish_reason='stop')
    result=execute(bridge,'abra o menu iniciar e clique em configuraçõe',task())
    assert model.call_count==1 and result['native_plan']['source']=='LLM_NATIVE_PLAN'
    bridge._run_system_sequence.assert_called_once()
    assert 'Plano do LLM' in result['reply']

def test_verified_start_with_planner_stop_keeps_receipt_and_never_clicks():
    from system_intent import system_sequence,execute_system_sequence
    plan=system_sequence('abra o menu iniciar e clique em configurações')
    run=Mock(return_value={'status':'EFFECT_VERIFIED','goal_verified':True,'dispatched':True,
                           'planner_feedback':{'status':'RECEIVED','decision':'stop'},'reply':'fixture'})
    r=execute_system_sequence(plan,run,lambda:None)
    assert r['status']=='PARTIAL' and run.call_count==1
    assert r['sequence_results'][0]['goal_verified'] and not r['goal_verified']


@pytest.mark.parametrize('utterance,target',[
    ('abra a calculadora','calculadora'),
    ('abra o VS Code','VS Code'),
    ('abra o programa Audacity','Audacity'),
])
def test_generic_application_semantic_plan_is_not_an_app_specific_recipe(utterance,target):
    import json
    from system_intent import validate_native_plan,native_app_candidate
    assert native_app_candidate(utterance)
    plan,code=validate_native_plan(json.dumps({'status':'execute','steps':[
        {'op':'open_application','evidence':utterance,'target':target}]}),utterance)
    assert code=='NATIVE_PLAN_VALIDATED'
    assert plan['steps'][0]['capability']=='open_application' and plan['steps'][0]['activation']=='start_search'

def test_generic_application_plan_requires_literal_and_no_unplanned_commands():
    import json
    from system_intent import validate_native_plan
    raw=json.dumps({'status':'execute','steps':[{'op':'open_application','evidence':'abra a calculadora','target':'PowerShell'}]})
    assert validate_native_plan(raw,'abra a calculadora')[0] is None
    raw=json.dumps({'status':'execute','steps':[{'op':'open_application','evidence':'abra a calculadora','target':'calculadora'}]})
    assert validate_native_plan(raw,'abra a calculadora e envie um e-mail')[0] is None

def test_start_app_binding_and_search_result_distinguish_web_from_installed_apps():
    from ui_motor_context import bind_start_app,search_result_match
    rows=[{'name':'Calculadora','id':'local.calc'},{'name':'Visual Studio Code','id':'local.code'},
          {'name':'Audacity','id':'local.audio'}]
    assert bind_start_app('calculator',rows)==rows[0]
    assert bind_start_app('VS Code',rows)==rows[1]
    assert bind_start_app('Audacity',rows)==rows[2]
    assert bind_start_app('unknown',rows) is None
    assert bind_start_app('Audacity',rows+[{'name':'Audacity','id':'other'}]) is None
    assert search_result_match('Calculadora','Calculadora, Aplicativo',False)
    assert search_result_match('Visual Studio Code','Visual Studio Code App',False)
    assert not search_result_match('Calculadora','Calculadora, Web',False)
    assert not search_result_match('Calculadora','Calculadora',False)

def test_start_search_skill_memorizes_steps_and_waits_for_actual_app():
    from ui_motor_context import execute_start_app_skill
    adapter=SimpleNamespace(observe_app=Mock(return_value=None),
        open_start=Mock(return_value={'status':'VERIFIED','code':'START_SEARCH_FOCUS','dispatched':True}),
        type_query=Mock(return_value={'status':'DISPATCHED','code':'QUERY_SENT_TO_SHELL','dispatched':True}),
        select_app=Mock(return_value={'status':'DISPATCHED','code':'LOCAL_APP_RESULT_ACTIVATED_ONCE','dispatched':True}),
        wait_app=Mock(return_value={'hwnd':1,'pid':2,'app':'Audacity.exe'}))
    report=Mock();app={'name':'Audacity','id':'local.audio'}
    result=execute_start_app_skill(app,adapter,lambda:None,report)
    assert result['goal_verified'] and report.call_count==4
    assert [r['step'] for r in result['app_search_steps']]==['open_start','type_query','select_app','confirm_app']
    assert result['app_search_steps'][1]['verified'] is False
    adapter.select_app.return_value={'status':'UNCONFIRMED','code':'LOCAL_APP_RESULT_NOT_UNIQUE'}
    adapter.wait_app.reset_mock()
    result=execute_start_app_skill(app,adapter,lambda:None)
    assert not result['goal_verified'] and 'LOCAL_APP_RESULT_NOT_UNIQUE' in result['reply']
    adapter.wait_app.assert_not_called()

def test_start_search_receipts_persist_without_raw_app_identity(tmp_path):
    from experience_journal import ExperienceJournal,record_app_search_step
    import sqlite3
    journal=ExperienceJournal(tmp_path)
    assert record_app_search_step(journal,'0'*32,{'id':'visible-app-identity'},1,
      {'step':'open_start','status':'VERIFIED','code':'START_SEARCH_FOCUS','verified':True,'dispatched':True})
    with sqlite3.connect(journal.path) as conn:
        row=conn.execute('SELECT app_fingerprint,step,verified FROM app_search_receipts').fetchone()
    assert len(row[0])==64 and row[0]!='visible-app-identity' and row[1:] == ('open_start',1)

def test_decider_native_application_is_grounded_and_routes_without_second_model():
    from intent_translation import parse
    from browser_task_plan import deliberate
    import json
    text='abra a calculadora'
    decision,code=parse(json.dumps({'capability':'open_application','target':'calculadora'}),text)
    assert code=='TRANSLATED' and decision['effect']=='open_application'
    bridge=SimpleNamespace(_open_semantic_application=Mock(return_value={'status':'EFFECT_VERIFIED','reply':'fixture'}))
    result=deliberate(bridge,text,task(),pretranslated=(decision,{'code':'TRANSLATED'}))
    assert result['status']=='EFFECT_VERIFIED'
    bridge._open_semantic_application.assert_called_once()


def test_compact_model_evidence_binds_original_clause_without_repeating_tokens():
    import json
    from system_intent import validate_native_plan
    text='abra o menu iniciar e clique em configurações'
    model={'status':'execute','steps':[{'op':'open_start_menu','evidence':'menu iniciar'},
                                       {'op':'open_settings_from_start','evidence':'configurações'}]}
    plan,code=validate_native_plan(json.dumps(model),text)
    assert code=='NATIVE_PLAN_VALIDATED' and len(plan['steps'])==2
    model['steps'][1]['evidence']='configuraçõe'
    assert validate_native_plan(json.dumps(model),'abra o menu iniciar e clique em configuraçõe')[0]
    model['steps'][1]['evidence']='configurações'
    assert validate_native_plan(json.dumps(model),'abra o menu iniciar e não clique em configurações')[0] is None
    assert validate_native_plan(json.dumps(model),'abra o menu iniciar e apague arquivos e clique em configurações')[0] is None
    app={'status':'execute','steps':[{'op':'open_application','evidence':'calculadora'}]}
    assert validate_native_plan(json.dumps(app),'abra a calculadora')[0]['steps'][0]['capability']=='open_application'


def test_command_catalog_lists_decider_and_manual_vision():
    from command_catalog import render_help,palette_commands
    helptext=render_help()
    for syntax in ('/decider teste','/decider status','/decider publico ::','/deskforge iniciar',
                   '/deskforge localizar monitor','/modelo operar-publico','/comandos','/visual criar'):
        assert syntax in helptext
        assert any(syntax in r['syntax'] for r in palette_commands())

def test_catalog_app_decision_uses_actual_installed_candidate_without_inventing_start():
    import json
    from ui_motor_context import retrieve_start_app_candidates,app_choice_schema,app_choice_prompt,validate_app_choice
    rows=[{'name':'Calculadora','id':'local.calc'},{'name':'Visual Studio Code','id':'local.code'},
          {'name':'Audacity','id':'local.audio'}]
    candidates=retrieve_start_app_candidates('abra a calculadora',rows)
    assert candidates==[{'name':'Calculadora','evidence':'calculadora'}]
    assert 'open_start_menu' not in app_choice_prompt('abra a calculadora',candidates)
    assert app_choice_schema(candidates)['properties']['candidate']['enum']==[-1,0]
    plan,code=validate_app_choice('{"decision":"open","candidate":0}','abra a calculadora',candidates)
    assert code=='APP_CHOICE_VALIDATED' and plan['steps'][0]['capability']=='open_application'
    for text in ('não abra a calculadora','abra a calculadora e apague arquivos','qual a calculadora?'):
        assert validate_app_choice('{"decision":"open","candidate":0}',text,candidates)[0] is None
    assert validate_app_choice('{"decision":"open","candidate":1}','abra a calculadora',candidates)[0] is None
    vscode=retrieve_start_app_candidates('abra o VS Code',rows)
    assert vscode==[{'name':'Visual Studio Code','evidence':'VS Code'}]
    none=retrieve_start_app_candidates('abra o aplicativo inexistente',rows)
    assert none==[]

def test_real_bridge_uses_short_choice_and_does_not_run_invalid_or_unselected_model(monkeypatch):
    import json
    import ui_motor_context
    rows=[{'name':'Calculadora','id':'local.calc'}]
    monkeypatch.setattr(ui_motor_context,'start_app_catalog',lambda:rows)
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_run_native_semantic_plan')
    ns={'time':time}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'native_plan_bridge','exec'),ns)
    model=Mock(return_value=SimpleNamespace(model='fixture',text='{"decision":"open","candidate":0}',output_tokens=12,finish_reason='stop'))
    bridge=SimpleNamespace(_budgeted_conversation=model,_push_event=Mock(),
        _open_semantic_application=Mock(return_value={'status':'EFFECT_VERIFIED','goal_verified':True,'reply':'fixture'}),
        _open_native_start_menu=Mock())
    result=ns['_run_native_semantic_plan'](bridge,'abra a calculadora',task())
    assert result['native_plan']['retrieval']=='START_APP_CATALOG'
    model.assert_called_once()
    assert model.call_args.kwargs['vehicle_stage']=='app_choice'
    bridge._open_semantic_application.assert_called_once()
    bridge._open_native_start_menu.assert_not_called()
    bridge._open_semantic_application.reset_mock()
    model.return_value=SimpleNamespace(model='fixture',text='{"decision":"other","candidate":-1}',output_tokens=11,finish_reason='stop')
    assert ns['_run_native_semantic_plan'](bridge,'abra a calculadora',task()) is None
    bridge._open_semantic_application.assert_not_called()

def test_decider_quota_header_and_status_counter_are_not_inference(monkeypatch):
    import inference_backend as ib
    from unittest.mock import Mock
    info=ib.decider_retry_info({'Retry-After':'37','X-RateLimit-Remaining':'0','X-RateLimit-Limit':'50'},now=1000)
    assert info['retry_after_seconds']==37 and info['rate_limit_remaining']==0 and info['retry_source']=='PROVIDER_HEADER'
    assert ib.decider_retry_info({},now=1000)['retry_after_seconds']==60
    monkeypatch.setattr(ib,'_api_key_material',lambda _:('','','fixture-secret'))
    fetch=Mock(return_value={'data':{'label':'fixture-secret','free_model_daily_requests':{'used':50,'limit':50,'remaining':0}}})
    monkeypatch.setattr(ib,'_free_remote_json',fetch)
    result=ib.decider_quota_status(task(),opener=Mock())
    assert result['free_requests']=={'used':50,'limit':50,'remaining':0}
    assert 'fixture-secret' not in str(result)
    assert fetch.call_args.args[1].get_method()=='GET' and fetch.call_args.args[1].full_url.endswith('/key')


def test_catalog_fallback_reads_shell_apps_folder_without_input(monkeypatch):
    import ui_motor_context as mc
    monkeypatch.setattr(mc,'_START_APPS_CACHE',(0.,()))
    monkeypatch.setattr(mc,'_START_FOLDER_CACHE',(0.,()))
    run=Mock(side_effect=[SimpleNamespace(returncode=1,stdout=b''),
        SimpleNamespace(returncode=0,stdout=b'{"Name":"Calculadora","AppID":"Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"}')])
    monkeypatch.setattr(mc.subprocess,'run',run)
    assert mc.start_app_catalog()==({'name':'Calculadora','id':'Microsoft.WindowsCalculator_8wekyb3d8bbwe!App'},)
    assert run.call_count==2
    assert 'shell:AppsFolder' in run.call_args.args[0][-1]
    assert mc.start_app_catalog()
    assert run.call_count==2


def test_missing_catalog_does_not_hand_small_model_unrelated_start_tools(monkeypatch):
    import ui_motor_context as mc
    monkeypatch.setattr(mc,'start_app_catalog',lambda:())
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_run_native_semantic_plan')
    ns={'time':time}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'native_plan_bridge','exec'),ns)
    model=Mock(return_value=SimpleNamespace(model='fixture',text='{"decision":"open","candidate":0}',output_tokens=12,finish_reason='stop'))
    bridge=SimpleNamespace(_budgeted_conversation=model,_push_event=Mock(),
        _open_semantic_application=Mock(return_value={'status':'TARGET_REQUIRED','goal_verified':False,'dispatched':False,'reply':'START_CATALOG_UNAVAILABLE'}),
        _open_native_start_menu=Mock())
    result=ns['_run_native_semantic_plan'](bridge,'abra a calculadora',task())
    assert result['native_plan']['retrieval']=='APP_LITERAL_REFERENCES'
    assert result['native_plan']['catalog_count']==0
    assert result['native_plan']['candidate_count']==1
    assert '"installed":false' in model.call_args.args[0]
    assert 'open_start_menu' not in model.call_args.args[0]
    assert model.call_args.kwargs['vehicle_stage']=='app_choice'
    bridge._open_semantic_application.assert_called_once()
    bridge._open_native_start_menu.assert_not_called()
    assert result['goal_verified'] is False
    bridge._open_semantic_application.reset_mock()
    model.return_value=SimpleNamespace(model='fixture',text='{"decision":"open","candidate":0}',output_tokens=12,finish_reason='stop')
    result=ns['_run_native_semantic_plan'](bridge,'não abra a calculadora',task())
    assert result['dispatched'] is False
    bridge._open_semantic_application.assert_not_called()


def test_partial_start_catalog_checks_apps_folder_only_on_true_miss(monkeypatch):
    import ui_motor_context as mc
    primary=[{'name':f'Outro {i}','id':f'local.{i}'} for i in range(8)]
    calc={'name':'Calculadora','id':'Microsoft.WindowsCalculator_8wekyb3d8bbwe!App'}
    monkeypatch.setattr(mc,'start_app_catalog',lambda:primary)
    extra=Mock(return_value=[calc])
    monkeypatch.setattr(mc,'apps_folder_catalog',extra)
    result,receipt=mc.resolve_start_application('calculadora',lambda:None)
    assert result==calc and receipt=={'primary_count':8,'secondary_count':1,'binding':'BOUND','source':'APPS_FOLDER'}
    extra.assert_called_once()
    extra.reset_mock()
    primary.extend([calc,{'name':'Calculadora','id':'different.app'}])
    result,receipt=mc.resolve_start_application('calculadora',lambda:None)
    assert result is None and receipt['binding']=='AMBIGUOUS'
    extra.assert_not_called()
    primary.pop()
    result,receipt=mc.resolve_start_application('calculadora',lambda:None)
    assert result==calc and receipt['source']=='START_CATALOG'
    extra.assert_not_called()


def test_partial_catalog_live_search_requires_verified_result_and_window(monkeypatch):
    import ui_motor_context as mc
    import threading
    monkeypatch.setattr(mc,'start_app_catalog',lambda:[{'name':'Outro','id':'local.other'}])
    monkeypatch.setattr(mc,'apps_folder_catalog',lambda:[])
    monkeypatch.setitem(sys.modules,'causal_trajectory',SimpleNamespace(WindowsAppResolver=SimpleNamespace(_start_menu_lock=threading.RLock())))
    monkeypatch.setitem(sys.modules,'execution_authority',SimpleNamespace(require_action_allowed=Mock()))
    adapter=SimpleNamespace(observe_app=Mock(return_value=None),
        open_start=Mock(return_value={'status':'VERIFIED','code':'START_SEARCH_FOCUS','dispatched':True}),
        type_query=Mock(return_value={'status':'DISPATCHED','code':'QUERY_SENT_TO_SHELL','dispatched':True}),
        select_app=Mock(return_value={'status':'UNCONFIRMED','code':'LOCAL_APP_RESULT_NOT_UNIQUE'}),
        wait_app=Mock())
    make=Mock(return_value=adapter)
    monkeypatch.setattr(mc,'_StartAppAdapter',make)
    receipt=mc.open_application_via_start('calculadora',None,None,task())
    assert receipt['app_catalog']['source']=='LIVE_SEARCH_REFERENCE'
    assert make.call_args.args[0]['identity_kind']=='LIVE_SEARCH_REFERENCE'
    assert receipt['code']=='LOCAL_APP_RESULT_NOT_UNIQUE' and not receipt['goal_verified']
    adapter.wait_app.assert_not_called()
    adapter.select_app.return_value={'status':'DISPATCHED','code':'LOCAL_APP_RESULT_ACTIVATED_ONCE','dispatched':True}
    adapter.wait_app.return_value={'pid':12,'hwnd':5}
    receipt=mc.open_application_via_start('calculadora',None,None,task())
    assert receipt['goal_verified'] and receipt['code']=='APP_WINDOW_VERIFIED'
    assert [r['step'] for r in receipt['app_search_steps']]==['open_start','type_query','select_app','confirm_app']
    assert mc.live_search_reference('calc & cmd') is None


def test_live_search_never_treats_reference_or_empty_aumid_as_process_identity(monkeypatch):
    import ui_motor_context as mc
    import uia_chat_readonly as reader
    adapter=object.__new__(mc._StartAppAdapter)
    adapter.expected_path=None
    adapter.app={'identity_kind':'LIVE_SEARCH_REFERENCE','id':'live-search:calculator','name':'Calculator'}
    assert adapter._app_identity_options()['app_id'] is None
    monkeypatch.setitem(sys.modules,'win32gui',SimpleNamespace(IsWindowVisible=lambda h:True,IsIconic=lambda h:False))
    monkeypatch.setitem(sys.modules,'win32process',SimpleNamespace(GetWindowThreadProcessId=lambda h:(1,888888)))
    proc=SimpleNamespace(name=lambda:'unrelated.exe',create_time=lambda:1.)
    monkeypatch.setitem(sys.modules,'psutil',SimpleNamespace(Process=lambda p:proc))
    monkeypatch.setattr(mc,'_match_process',lambda *a,**k:False)
    monkeypatch.setattr(mc,'_process_aumid',lambda p:'')
    monkeypatch.setattr(reader,'inspect_window',lambda h:{'hwnd':h,'pid':888888,'started':1.,'rect':(0,0,10,10)})
    assert mc._bound_app_window(123,'Calculator',**adapter._app_identity_options()) is None
    assert mc._bound_app_window(123,'Calculator',app_id='') is None
    assert mc._bound_app_window(123,'Calculator',app_id='Sample!App') is None
    monkeypatch.setattr(mc,'_process_aumid',lambda p:'Sample!App')
    assert mc._bound_app_window(123,'Calculator',app_id='Sample!App')['pid']==888888


def test_search_result_with_nested_label_and_category_and_detail_open_button():
    from ui_motor_context import select_search_targets
    def row(parent,name,kind,**kw):
        return {'parent':parent,'name':name,'type':kind,'eligible':True,**kw}
    rows=[row(None,'Search','WindowControl'),row(0,'Melhor correspondência','GroupControl'),
          row(1,'','ListItemControl',selected=True),row(2,'Calculadora','TextControl'),
          row(2,'Aplicativo','TextControl'),row(0,'','PaneControl'),
          row(5,'Calculadora','TextControl'),row(5,'Aplicativo','TextControl'),
          row(5,'Abrir','ButtonControl',focusable=True)]
    assert select_search_targets('calculadora',rows)==([(8,'OPEN_BUTTON')],'LOCAL_APP_OPEN_BUTTON')
    assert select_search_targets('calculadora',rows[:5])==([(2,'APP_ROW')],'LOCAL_APP_ROW')
    rows[4]['name']='Resultado da Web'
    assert select_search_targets('calculadora',rows[:5])[0]==[]
    assert select_search_targets('paint',rows)[0]==[]


def test_search_ambiguity_does_not_activate_open_button_or_enter():
    from ui_motor_context import select_search_targets
    def row(parent,name,kind):return {'parent':parent,'name':name,'type':kind,'eligible':True}
    rows=[row(None,'Search','WindowControl'),row(0,'Aplicativos','GroupControl'),
          row(1,'Calculadora','ListItemControl'),row(1,'Calculadora','ListItemControl'),
          row(0,'','PaneControl'),row(4,'Calculadora','TextControl'),
          row(4,'Aplicativo','TextControl'),row(4,'Abrir','ButtonControl')]
    assert select_search_targets('calculadora',rows)==([], 'LOCAL_APP_RESULT_AMBIGUOUS')
    # A generic Open button without the actual app label/category is not bound.
    assert select_search_targets('calculadora',[row(None,'Search','WindowControl'),row(0,'Abrir','ButtonControl')])[0]==[]


@pytest.mark.parametrize('route,focus,selected,query,invoke,expected',[
    ('OPEN_BUTTON',False,False,False,True,'OPEN_BUTTON_INVOKED'),
    ('APP_ROW',True,False,False,False,'LOCAL_APP_RESULT_ENTER_ONCE'),
    ('APP_ROW',False,True,True,False,'LOCAL_APP_RESULT_ENTER_ONCE'),
    ('APP_ROW',False,True,False,False,'APP_RESULT_NOT_ACTUATABLE'),
])
def test_search_activation_uses_only_bound_button_or_verified_enter(monkeypatch,route,focus,selected,query,invoke,expected):
    import ui_motor_context as mc
    from contextlib import nullcontext
    monkeypatch.setitem(sys.modules,'uiautomation',SimpleNamespace(UIAutomationInitializerInThread=lambda:nullcontext()))
    monkeypatch.setitem(sys.modules,'win32gui',SimpleNamespace(WindowFromPoint=lambda p:55))
    monkeypatch.setitem(sys.modules,'win32process',SimpleNamespace(GetWindowThreadProcessId=lambda hwnd:(1,5)))
    monkeypatch.setitem(sys.modules,'psutil',SimpleNamespace(Process=lambda pid:SimpleNamespace(name=lambda:'SearchHost.exe')))
    adapter=object.__new__(mc._StartAppAdapter)
    adapter.app={'name':'Calculadora'};adapter.budget=task();adapter._shell_focus=Mock(return_value=55)
    adapter._check=Mock();adapter.effector=SimpleNamespace(send_hotkey=Mock(return_value=True))
    invoke_method=Mock()
    node=SimpleNamespace(HasKeyboardFocus=focus,IsKeyboardFocusable=False,
        GetInvokePattern=lambda:SimpleNamespace(pattern=True,Invoke=invoke_method) if invoke else None)
    adapter._selected=Mock(return_value=selected);adapter._query_has_focus=Mock(return_value=query)
    adapter._point_on_surface=Mock(return_value=True)
    adapter._result_nodes=Mock(return_value=[((5,(1,2),(10,10,100,50),route,55),node)])
    result=adapter.select_app()
    assert result['code']==expected
    if invoke:invoke_method.assert_called_once();adapter.effector.send_hotkey.assert_not_called()
    elif expected=='LOCAL_APP_RESULT_ENTER_ONCE':adapter.effector.send_hotkey.assert_called_once_with(['enter'])
    else:adapter.effector.send_hotkey.assert_not_called();assert not result['dispatched']


def test_shell_scan_traverses_hidden_wrapper_and_distinct_search_surface(monkeypatch):
    import ui_motor_context as mc
    monkeypatch.setitem(sys.modules,'psutil',SimpleNamespace(Process=lambda pid:SimpleNamespace(name=lambda:'SearchHost.exe')))
    def ctrl(name,kind,rid,children=(),hidden=False):
        return SimpleNamespace(Name=name,ControlTypeName=kind,ProcessId=5,
            BoundingRectangle=SimpleNamespace(left=10,top=10,right=150,bottom=80),
            IsOffscreen=hidden,IsPassword=False,IsEnabled=True,HasKeyboardFocus=False,IsKeyboardFocusable=False,
            GetRuntimeId=lambda:(rid,),GetChildren=lambda:list(children))
    label=ctrl('Calculadora','TextControl',4)
    category=ctrl('Aplicativo','TextControl',5)
    row=ctrl('','ListItemControl',3,(label,category))
    wrapper=ctrl('','PaneControl',2,(row,),hidden=True)
    roots={10:ctrl('Iniciar','WindowControl',1),20:ctrl('Pesquisar','WindowControl',6,(wrapper,))}
    adapter=object.__new__(mc._StartAppAdapter);adapter.app={'name':'calculadora'};adapter.budget=task()
    adapter._search_surfaces=Mock(return_value=[10,20])
    adapter._selected=Mock(return_value=False)
    auto=SimpleNamespace(ControlFromHandle=lambda hwnd:roots[hwnd])
    result=adapter._result_nodes(auto)
    assert len(result)==1 and result[0][0][-1]==20
    assert adapter._search_diagnostics['surfaces']==2


def _ocr_fixture():
    def row(text,x,y,w=125,h=18):
        return {'texto':text,'x':x,'y':y,'w':w,'h':h,'confianca':.96}
    return [row('calculadora',45,16),row('Melhor correspondência',25,81,180),
            row('Calculadora',70,125),row('Aplicativo',70,149),row('Calculadora',420,125)]


def test_visual_best_match_requires_actual_local_app_category():
    from ui_motor_context import visual_best_match
    rows=_ocr_fixture()
    result=visual_best_match('calculadora',rows,750,540)
    assert result and result['query_visible'] and len(result['boxes'])==3
    rows[3]['texto']='Resultado da Web'
    assert visual_best_match('calculadora',rows,750,540) is None
    rows=_ocr_fixture();rows.pop(1)
    assert visual_best_match('calculadora',rows,750,540) is None


@pytest.mark.parametrize('stable,keyboard,expected',[(True,True,True),(False,True,False),(True,False,False)])
def test_visual_fallback_checks_ownership_fresh_pixels_and_keyboard(monkeypatch,stable,keyboard,expected):
    import ui_motor_context as mc
    from PIL import Image
    original=Image.new('RGB',(750,540),'white');latest=original.copy()
    if not stable:latest.putpixel((35,85),(0,0,0))
    capture=Mock(side_effect=[original,latest])
    monkeypatch.setitem(sys.modules,'ui_ocr_grounding',SimpleNamespace(_capture=capture,
        _eye=lambda:SimpleNamespace(extrair_texto_e_coordenadas=lambda image:_ocr_fixture()),_owner=lambda p,w:True))
    adapter=object.__new__(mc._StartAppAdapter);adapter.app={'name':'calculadora'};adapter.budget=task()
    adapter._search_surfaces=Mock(return_value=[20]);adapter._search_roi=Mock(return_value=(0,0,750,540))
    adapter._query_has_focus=Mock(return_value=False);adapter._query_keyboard_state=(20,21)
    adapter._keyboard_state=Mock(return_value=(20,21) if keyboard else (20,22))
    adapter._shell_focus=Mock(return_value=20);adapter._pace=Mock();adapter._check=Mock()
    adapter._search_diagnostics={'code':'LOCAL_APP_LABEL_NOT_OBSERVED','nodes':6,'matches':0}
    adapter.effector=SimpleNamespace(send_hotkey=Mock())
    result=adapter._visual_search_enter(None)
    if expected:
        assert result['code']=='VISUAL_BEST_MATCH_ENTER_ONCE'
        adapter.effector.send_hotkey.assert_called_once_with(['enter'])
    else:
        assert result is None
        adapter.effector.send_hotkey.assert_not_called()


def test_observed_windows_system_calculator_result_and_normal_open():
    from ui_motor_context import select_search_targets,search_result_match
    def row(parent,name,kind,**kw):
        return {'parent':parent,'name':name,'type':kind,'eligible':True,**kw}
    # Derived only from observable labels in the 25/12 screenshot. No
    # private document names are stored; exact Windows accessibility tree
    # remains unknown, so model both common row and action-pane structures.
    rows=[row(None,'Pesquisa','WindowControl'),row(0,'Melhor correspondência','GroupControl'),
          row(1,'','ListItemControl',selected=True),row(2,'Calculator','TextControl'),
          row(2,'Sistema','TextControl'),row(0,'Documentos','GroupControl'),
          row(5,'other.txt','ListItemControl'),row(0,'','PaneControl',focusable=True),
          row(7,'Calculator','TextControl'),row(7,'Sistema','TextControl'),
          row(7,'Abrir','ListItemControl'),row(7,'Executar como administrador','ListItemControl'),
          row(7,'Abrir local do arquivo','ListItemControl'),row(7,'Fixar em Iniciar','ListItemControl')]
    assert search_result_match('calculadora','Calculator, Sistema',False)
    assert search_result_match('calculadora','Calculator System',False)
    assert select_search_targets('calculadora',rows)==([(10,'OPEN_BUTTON')],'LOCAL_APP_OPEN_BUTTON')
    assert select_search_targets('calculadora',rows[:5])==([(2,'APP_ROW')],'LOCAL_APP_ROW')
    rows[10]['name']='Executar como administrador'
    assert select_search_targets('calculadora',rows)[0]==[(2,'APP_ROW')]
    rows[4]['name']='Resultado da Web'
    rows[9]['name']='Resultado da Web'
    assert select_search_targets('calculadora',rows)[0]==[]
    # Merely being under a generic System heading does not bind a result.
    assert select_search_targets('calculadora',[row(None,'Pesquisa','WindowControl'),
        row(0,'Sistema','GroupControl'),row(1,'Calculator','ListItemControl')])[0]==[]


def test_observed_windows_system_calculator_visual_regression():
    from ui_motor_context import visual_best_match
    def row(text,x,y,w,h=18):
        return {'texto':text,'x':x,'y':y,'w':w,'h':h,'confianca':.97}
    # Approximate boxes relative to the actual 831x865 search pane.
    rows=[row('calculadora',77,28,80),row('Melhor correspondência',34,125,160),
          row('Calculator',70,168,65),row('Sistema',70,190,48),
          row('Documentos',37,233,85),row('Calculator',551,228,85),
          row('Sistema',569,255,48),row('Abrir',438,320,30),
          row('Executar como administrador',438,351,180)]
    evidence=visual_best_match('calculadora',rows,831,865)
    assert evidence and evidence['query_visible']
    assert evidence['boxes'][1]==(70,168,135,186)
    assert evidence['boxes'][2]==(70,190,118,208)
    rows[3]['texto']='Site'
    assert visual_best_match('calculadora',rows,831,865) is None


def test_r39_identity_channels_and_new_visible_window(monkeypatch):
    import ui_motor_context as mc
    proc=SimpleNamespace(name=lambda:'CalculatorApp.exe',exe=Mock(side_effect=PermissionError))
    assert mc._match_process('calculadora',proc,'invalid/path')
    proc.exe.assert_not_called()
    old={'hwnd':1,'pid':10,'started':1}
    new={'hwnd':2,'pid':20,'started':2}
    assert mc._new_app_window([old],[old,new])==new
    assert mc._new_app_window([old],[old]) is None
    assert mc._new_app_window([], [old,new]) is None


def test_r39_start_with_mouse_preserves_one_model_selected_modality():
    import json
    from system_intent import validate_native_plan
    text='abra o menu iniciar com o mouse'
    raw=json.dumps({'status':'execute','steps':[{'op':'click_start_menu','evidence':text}]})
    plan,code=validate_native_plan(raw,text)
    assert code=='NATIVE_PLAN_VALIDATED'
    assert plan['steps']==[{'capability':'open_start_menu','activation':'invoke'}]
    raw=json.dumps({'status':'execute','steps':[{'op':'open_start_menu','evidence':text}]})
    assert validate_native_plan(raw,text)[0] is None
    raw=json.dumps({'status':'execute','steps':[{'op':'click_start_menu','evidence':'abra o menu iniciar'}]})
    assert validate_native_plan(raw,'abra o menu iniciar')[0] is None


def test_r39_scope_retrieval_not_a_fixed_calculator_phrase():
    from ui_motor_context import observed_app_scope
    assert observed_app_scope('na calculadora faça 2 x 2')=='calculator'
    assert observed_app_scope('calcule 7 vezes 8 na calculadora')=='calculator'
    assert observed_app_scope('no Paint escolha a cor vermelha')=='paint'
    assert observed_app_scope('no editor de imagens faça uma seleção',[{'app':'Photo.exe','product_labels':['editor de imagens']}])=='photo'
    assert observed_app_scope('na calculadora faça 2 x 2 e no Paint escolha uma cor') is None
    assert observed_app_scope('o que é uma calculadora?') is None


def _r39_row(i,name,kind='ButtonControl',pid=5):
    return {'runtime_id':(i,), 'name':name,'automation_id':str(i),'process_id':pid,'rect':(0,0,20,20),
            'control_type':kind,'is_enabled':True,'is_offscreen':False,'is_password':False,'invoke_supported':kind=='ButtonControl'}


def test_r39_model_bound_sequence_tracks_every_native_effect_without_replay():
    import json
    from ui_motor_context import scoped_button_snapshot,parse_scoped_button_plan,execute_scoped_button_plan
    rows=[_r39_row(1,'Two'),_r39_row(2,'Multiply by'),_r39_row(3,'Equals'),_r39_row(4,'Display is 0','TextControl')]
    def snap(label):
        return scoped_button_snapshot({'pid':5},rows[:3]+[_r39_row(4,label,'TextControl')])
    snapshots=[snap(label) for label in ('Display is 0','Display is 2','2 ×','Display is 2','Display is 4')]
    raw=json.dumps({'status':'execute','steps':[0,1,0,2],'expected':'4'})
    plan=parse_scoped_button_plan(raw,'na calculadora faça 2 x 2',snapshots[0])
    assert plan is not None
    position=[0];calls=[]
    def observe(wait=False,before=None):return snapshots[position[0]]
    def invoke(button):
        calls.append(button['name']);position[0]+=1
        return {'status':'GOAL_UNVERIFIED'}
    output=execute_scoped_button_plan(plan,snapshots[0],observe,invoke,lambda:None)
    assert calls==['Two','Multiply by','Two','Equals']
    assert output['code']=='UI_EXPECTED_DISPLAY_OBSERVED' and output['observed_result']==['Display is 4']
    assert output['goal_verified'] is False # display observation only, not semantic proof
    assert len(output['ui_receipts'])==4
    output=execute_scoped_button_plan(plan,snapshots[0],lambda **kw:snapshots[0],Mock(return_value={'status':'GOAL_UNVERIFIED'}),lambda:None)
    assert len(output['ui_receipts'])==1 and output['code']=='UI_EFFECT_UNCONFIRMED'


def test_r39_plan_rejects_invented_buttons_and_noncommand():
    import json
    from ui_motor_context import scoped_button_snapshot,parse_scoped_button_plan
    snapshot=scoped_button_snapshot({'pid':5},[_r39_row(1,'Two'),_r39_row(2,'Delete file'),_r39_row(3,'Other owner',pid=6)])
    for raw,text in [
        ({'status':'execute','steps':[2],'expected':'4'},'na calculadora faça 2 x 2'),
        ({'status':'execute','steps':[1],'expected':''},'na calculadora faça 2 x 2'),
        ({'status':'execute','steps':[0],'expected':'4'},'na calculadora não faça 2 x 2'),
        ({'status':'execute','steps':[0],'expected':'4'},'na calculadora quanto é 2 x 2?')]:
        assert parse_scoped_button_plan(json.dumps(raw),text,snapshot) is None
    assert len(snapshot['buttons'])==2


def test_r40_classic_calculator_actual_process_identity_and_scope(monkeypatch):
    """The observed Windows process is win32calc.exe, not CalculatorApp.exe."""
    from intent_grounding import canonical_app
    from system_intent import app_process_names
    import ui_motor_context as mc
    import uia_chat_readonly as reader
    assert canonical_app('win32calc.exe')=='calculator'
    assert 'win32calc.exe' in app_process_names('calculadora')
    assert 'CalculatorApp.exe'.lower() in app_process_names('win32calc')
    processes={101:SimpleNamespace(name=lambda:'ApplicationFrameHost.exe',create_time=lambda:1.),
               102:SimpleNamespace(name=lambda:'win32calc.exe',create_time=lambda:2.)}
    monkeypatch.setitem(sys.modules,'psutil',SimpleNamespace(Process=lambda p:processes[p]))
    def enum_windows(callback,arg):
        for h in (201,202):callback(h,arg)
    monkeypatch.setitem(sys.modules,'win32gui',SimpleNamespace(
        EnumWindows=enum_windows,EnumChildWindows=lambda hwnd,callback,arg:None,
        IsWindowVisible=lambda h:True,IsIconic=lambda h:False))
    monkeypatch.setitem(sys.modules,'win32process',SimpleNamespace(GetWindowThreadProcessId=lambda h:(1,{201:101,202:102}[h])))
    monkeypatch.setattr(reader,'inspect_window',lambda h:{'hwnd':h,'pid':{201:101,202:102}[h],
        'started':{201:1.,202:2.}[h],'rect':(0,0,240,320)})
    match=mc._app_windows('calculadora')
    assert len(match)==1 and match[0]['hwnd']==202 and match[0]['app']=='win32calc.exe'
    assert mc._app_windows('calculator')==match
    assert mc.observed_app_scope('na calculadora faça 2 x 2',[{'app':'win32calc.exe','product_labels':['Calculadora']}])=='calculator'


def test_r40_localized_executable_metadata_alias_does_not_accept_arbitrary_titles(monkeypatch):
    import ui_motor_context as mc
    import app_identity
    proc=SimpleNamespace(name=lambda:'DifferentExecutable.exe')
    monkeypatch.setattr(app_identity,'observed_labels',lambda _:['Calculator'])
    assert mc._match_process('calculadora',proc)
    monkeypatch.setattr(app_identity,'observed_labels',lambda _:['Browser'])
    assert not mc._match_process('calculadora',proc)


def test_r41_exact_observed_button_names_and_json_diagnostics():
    import json
    from ui_motor_context import scoped_button_snapshot,scoped_button_refs,scoped_button_plan_schema,diagnose_scoped_button_plan
    observed=scoped_button_snapshot({'pid':5},[_r39_row(1,'2'),_r39_row(2,'×'),_r39_row(3,'=')])
    assert scoped_button_refs(observed)=={'2':0,'×':1,'=':2}
    assert scoped_button_plan_schema(observed)['properties']['steps']['items']['enum']==['2','×','=']
    plan,code=diagnose_scoped_button_plan(json.dumps({'status':'execute','steps':['2','×','2','='],'expected':'4'}),'na calculadora faça 2 x 2',observed)
    assert code=='UI_PLAN_VALIDATED' and plan['steps']==[0,1,0,2]
    assert diagnose_scoped_button_plan('bad','na calculadora faça 2 x 2',observed)[1]=='UI_PLAN_INVALID_JSON'
    for refs in ([2],['inventado']):
        assert diagnose_scoped_button_plan(json.dumps({'status':'execute','steps':refs,'expected':'4'}),'na calculadora faça 2 x 2',observed)[1]=='UI_PLAN_UNBOUND_BUTTON'
    assert diagnose_scoped_button_plan(json.dumps({'status':'execute','steps':['2'],'expected':4}),'na calculadora faça 2 x 2',observed)[0]['expected']=='4'
    assert diagnose_scoped_button_plan(json.dumps({'status':'execute','steps':['2'],'expected':{'fake':4}}),'na calculadora faça 2 x 2',observed)[1]=='UI_PLAN_EXPECTED_NOT_TEXT'
    duplicates=scoped_button_snapshot({'pid':5},[_r39_row(1,'2'),_r39_row(2,'2')])
    assert list(scoped_button_refs(duplicates))==['#0: 2','#1: 2']
    assert diagnose_scoped_button_plan(json.dumps({'status':'execute','steps':['2'],'expected':''}),'na calculadora faça 2 x 2',duplicates)[0] is None


def test_r41_deskforge_coordinates_persist_only_after_native_agreement(tmp_path):
    import json
    from ui_concept_schemas import UIConceptSchemas
    window={'app':'example.exe','rect':(100,100,300,300)}
    first={'name':'First','automation_id':'1','rect':(110,110,150,150)}
    second={'name':'Second','automation_id':'2','rect':(160,110,200,150)}
    buttons=[first,second]
    path=tmp_path/'memory.json'
    memory=UIConceptSchemas(path,engine=object())
    point={'source':'LOCAL_DESKFORGE_POINT','pixel_stability_verified':True,'point':(130,130)}
    assert not memory.learn_button_hotspot(window,buttons,first,point)
    assert not memory.learn_button_hotspot(window,buttons,second,point,native_hit_verified=True)
    assert memory.learn_button_hotspot(window,buttons,first,point,native_hit_verified=True)=='PERSISTED'
    stored=json.loads(path.read_text())['button_hotspots'][0]
    assert stored['point']==[150,150] and 'First' not in json.dumps(stored)
    restored=UIConceptSchemas(path,engine=object())
    moved={'app':'example.exe','rect':(200,300,400,500)}
    shifted=[{**b,'rect':(b['rect'][0]+100,b['rect'][1]+200,b['rect'][2]+100,b['rect'][3]+200)} for b in buttons]
    hint=restored.button_hotspot(moved,shifted,shifted[0])
    assert hint['point']==(230,330) and hint['requires_native_revalidation'] and not hint['action_authorized'] and hint['persistence']=='PERSISTED'
    assert restored.button_hotspot(moved,[{**shifted[0],'rect':(201,301,215,315)},shifted[1]],shifted[0]) is None
    assert restored.button_hotspot({**moved,'app':'another.exe'},shifted,shifted[0]) is None


def test_r42_reanchor_after_read_only_inference_allows_old_input_tick_to_change():
    from uia_control_executor import reanchor_ui_input
    t=[0.]
    snapshots=iter([{'tick':20,'idle_ms':0},{'tick':21,'idle_ms':120},{'tick':21,'idle_ms':850},{'tick':21,'idle_ms':870}])
    r=reanchor_ui_input({'buttons':['observed']},(101,202),observe=lambda:{'buttons':['observed']},
        foreground=lambda:202,snapshot=lambda:next(snapshots),check_active=lambda:None,deadline=5.,
        clock=lambda:t[0],sleep=lambda seconds:t.__setitem__(0,t[0]+seconds))
    assert r['code']=='UI_INPUT_REANCHORED' and r['baseline']['tick']==21 and r['focus']==202
    assert t[0]>0


@pytest.mark.parametrize('scene,focus,expected',[({'buttons':['changed']},101,'UI_SCENE_CHANGED'),
    ({'buttons':['observed']},999,'FOCUS_CHANGED')])
def test_r42_reanchor_never_admits_changed_scene_or_unrelated_focus(scene,focus,expected):
    from uia_control_executor import reanchor_ui_input
    r=reanchor_ui_input({'buttons':['observed']},(101,202),observe=lambda:scene,
        foreground=lambda:focus,snapshot=lambda:{'tick':45,'idle_ms':1000},
        check_active=lambda:None,deadline=time.monotonic()+4)
    assert r['code']==expected and 'baseline' not in r


def test_r42_input_that_never_becomes_idle_times_out_without_dispatch():
    from uia_control_executor import reanchor_ui_input
    now=[0.]
    scan=Mock()
    r=reanchor_ui_input({'buttons':['observed']},(101,),observe=scan,
        foreground=lambda:101,snapshot=lambda:{'tick':int(now[0]*1000),'idle_ms':0},
        check_active=lambda:None,deadline=5,wait_seconds=.35,clock=lambda:now[0],
        sleep=lambda s:now.__setitem__(0,now[0]+s))
    assert r['code']=='USER_INPUT_BUSY';scan.assert_not_called()


def test_r42_change_during_dispatch_is_not_rebased_or_claimed():
    from ui_motor_context import execute_scoped_button_plan,scoped_button_snapshot
    snap=scoped_button_snapshot({'pid':5},[_r39_row(1,'2'),_r39_row(4,'0','TextControl')])
    invoke=Mock(return_value={'status':'GOAL_UNVERIFIED'})
    result=execute_scoped_button_plan({'steps':[0,0],'expected':'22'},snap,
        lambda wait=False,before=None:None if wait else snap,invoke,lambda:None)
    assert result['code']=='UI_EFFECT_UNCONFIRMED';invoke.assert_called_once()
    result=execute_scoped_button_plan({'steps':[0],'expected':'2'},snap,lambda **kw:snap,
        Mock(return_value={'status':'ACTION_BLOCKED','reason':'FOCUS_CHANGED'}),lambda:None)
    assert result['blocked_reason']=='FOCUS_CHANGED' and not result['dispatched']


@pytest.mark.parametrize('path_configured',[False,True])
def test_r43_never_claim_persistence_without_successful_replace(tmp_path,monkeypatch,path_configured):
    import ui_concept_schemas as schemas
    path=tmp_path/'memory.json' if path_configured else None
    memory=schemas.UIConceptSchemas(path,engine=object())
    window={'app':'example.exe','rect':(0,0,200,200)}
    button={'name':'First','automation_id':'1','rect':(10,10,70,70)}
    point={'source':'LOCAL_DESKFORGE_POINT','pixel_stability_verified':True,'point':(30,30)}
    def fail_replace(*args):raise OSError('synthetic failed replace')
    monkeypatch.setattr(schemas.os,'replace',fail_replace)
    assert memory.learn_button_hotspot(window,[button],button,point,native_hit_verified=True)=='SESSION_ONLY'
    assert memory.button_hotspot(window,[button],button)['persistence']=='SESSION_ONLY'
    assert memory.summary()['deskforge_button_hotspots_persisted']==0
    if path is not None:
        assert not path.exists()
        assert schemas.UIConceptSchemas(path,engine=object()).button_hotspot(window,[button],button) is None


def test_r43_replacement_failure_does_not_claim_old_different_point_as_persisted(tmp_path,monkeypatch):
    import ui_concept_schemas as schemas
    path=tmp_path/'memory.json'
    memory=schemas.UIConceptSchemas(path,engine=object())
    window={'app':'example.exe','rect':(0,0,200,200)}
    button={'name':'First','automation_id':'1','rect':(10,10,70,70)}
    point={'source':'LOCAL_DESKFORGE_POINT','pixel_stability_verified':True,'point':(30,30)}
    assert memory.learn_button_hotspot(window,[button],button,point,native_hit_verified=True)=='PERSISTED'
    def fail_replace(*args):raise OSError('synthetic failed replace')
    monkeypatch.setattr(schemas.os,'replace',fail_replace)
    assert memory.learn_button_hotspot(window,[button],button,{**point,'point':(40,40)},native_hit_verified=True)=='SESSION_ONLY'
    assert memory.button_hotspot(window,[button],button)['point']==(40,40)
    assert memory.button_hotspot(window,[button],button)['persistence']=='SESSION_ONLY'
    restored=schemas.UIConceptSchemas(path,engine=object())
    assert restored.button_hotspot(window,[button],button)['point']==(30,30)
    assert restored.button_hotspot(window,[button],button)['persistence']=='PERSISTED'


def test_r45_same_semantic_control_in_multiple_grammatical_orders():
    import json
    from intent_translation import parse
    from ui_motor_context import scoped_button_snapshot,bind_single_semantic_control
    snapshot=scoped_button_snapshot({'pid':5},[_r39_row(1,'Limpeza de memória'),_r39_row(2,'1'),_r39_row(3,'2')])
    for text in ('clique no botão 2 da calculadora','na calculadora clique no botão 2',
                 'calculadora, acione 2','aperte 2 usando a calculadora'):
        proposal={'capability':'activate_application_control','target':'calculadora','control':'2'}
        decision,code=parse(json.dumps(proposal),text)
        assert code=='TRANSLATED' and decision['effect']=='activate_application_control'
        plan,code=bind_single_semantic_control(text,decision['control'],snapshot)
        assert code=='UI_PLAN_VALIDATED' and plan['steps']==[2]
    assert parse(json.dumps(proposal),'na calculadora clique no botão 1')[0] is None


def test_r45_wrong_eight_step_plan_not_admitted_for_single_semantic_goal():
    import json
    from ui_motor_context import scoped_button_snapshot,diagnose_scoped_button_plan,scoped_button_plan_schema,bind_single_semantic_control
    snapshot=scoped_button_snapshot({'pid':5},[_r39_row(1,'Limpeza de memória'),_r39_row(2,'1'),_r39_row(3,'2')])
    text='clique no botão 2 da calculadora'
    wrong={'status':'execute','steps':['Limpeza de memória']+['1']*7,'expected':'4'}
    assert diagnose_scoped_button_plan(json.dumps(wrong),text,snapshot,max_steps=1)[1]=='UI_PLAN_INVALID_STEPS'
    assert scoped_button_plan_schema(snapshot,max_steps=1)['properties']['steps']['maxItems']==1
    assert bind_single_semantic_control(text,'Limpeza de memória',snapshot)[0] is None
    assert bind_single_semantic_control('na calculadora aperte 2 e depois 1','2',snapshot)[0] is None
    assert bind_single_semantic_control('não pressione 2 na calculadora','2',snapshot)[0] is None


def test_r45_semantic_route_dispatches_application_contract_not_preposition():
    from browser_task_plan import deliberate
    from intent_translation import parse
    from types import SimpleNamespace
    from unittest.mock import Mock
    import json
    b=SimpleNamespace(_run_scoped_button_plan=Mock(return_value={'status':'OBSERVED','dispatched':False}))
    for text in ('clique no botão 2 da calculadora','na calculadora clique no botão 2'):
        decision,code=parse(json.dumps({'capability':'activate_application_control','target':'calculadora','control':'2'}),text)
        r=deliberate(b,text,task(),pretranslated=(decision,{'code':code,'model':'small'}))
        assert r['status']=='OBSERVED'
        assert b._run_scoped_button_plan.call_args.kwargs=={'intent_mode':'single','source_control':'2','intent_model':'small'}
    decision,code=parse(json.dumps({'capability':'operate_application','target':'calculadora'}),'faça 2 vezes 2 com a calculadora')
    r=deliberate(b,'faça 2 vezes 2 com a calculadora',task(),pretranslated=(decision,{'code':code,'model':'small'}))
    assert b._run_scoped_button_plan.call_args.kwargs['intent_mode']=='sequence'


def test_r45_no_action_conversation_recovery_and_plan_review():
    from browser_task_plan import deliberate
    from ui_motor_context import scoped_plan_review_accepted,scoped_plan_review_prompt,scoped_button_snapshot
    from types import SimpleNamespace
    from unittest.mock import Mock
    answer=Mock(return_value={'status':'CONVERSATION','dispatched':False})
    r=deliberate(SimpleNamespace(),'oi',task(),answer=answer,pretranslated=(None,{'code':'INVALID_SCREEN_SCOPE'}))
    assert r['status']=='CONVERSATION' and r['intent_translation']['fallback']=='READ_ONLY_CONVERSATION'
    snap=scoped_button_snapshot({'pid':5},[_r39_row(1,'2'),_r39_row(2,'1')])
    prompt=scoped_plan_review_prompt('clique no botão 2 da calculadora','calculator',{'steps':[1],'expected':''},snap,single=True,source_control='2')
    assert 'clique no botão 2 da calculadora' in prompt and '"proposed_buttons":["1"]' in prompt
    assert scoped_plan_review_accepted('{"verdict":"matches","required_steps":1}',1)
    assert not scoped_plan_review_accepted('{"verdict":"matches","required_steps":1}',8)
    for bad in ('{"verdict":"mismatch"}','{"verdict":"uncertain"}','{"verdict":"matches","extra":1}','yes'):
        assert not scoped_plan_review_accepted(bad,1)
