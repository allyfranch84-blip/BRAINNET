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
    assert src.index('self._open_native_start_menu(task_budget)')<src.index('result = deliberate(self, text,')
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
    from browser_task_plan import grounded_fast_path
    assert start_menu_goal(text)=='invoke'
    assert grounded_fast_path(text)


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
