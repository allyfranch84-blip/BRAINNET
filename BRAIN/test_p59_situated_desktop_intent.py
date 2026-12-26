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
    return json.dumps({'action':action,'window':window,'monitor':monitor,'target':target,
        'target_role':'text_entry' if action in ('focus_field','move_to_control','interact_control') else ''})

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
    w,m=fixture();row={'process_id':20,'is_enabled':True,'is_offscreen':False,'control_type':'EditControl','keyboard_focusable':True,'is_password':False,'value_readonly':False,'runtime_id':(1,2),'rect':(500,900,1500,990),'name':'Mensagem'}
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


def integrated_bridge(monkeypatch,*,changed=False):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import situated_desktop_intent as native
    import uia_control_executor
    from test_v97r22_production import make_bridge
    w,m=fixture()
    b=make_bridge();b._window=object()
    b._kernel.perceptual_present=Mock()
    b._kernel.perceptual_present.snapshot.return_value={'channels':{'windows':{'status':'OBSERVED'}},'windows':list(w.values())}
    b._global_proprioception=Mock()
    b._global_proprioception.snapshot.return_value={'status':'OBSERVED','monitors':list(m.values())}
    b._kernel.eye=Mock()
    b._kernel.eye.scan_uia_properties.return_value=[{'process_id':20,'is_enabled':True,'is_offscreen':False,
       'control_type':'EditControl','keyboard_focusable':True,'is_password':False,'value_readonly':False,'runtime_id':(1,2),'rect':(500,900,1500,990),'name':'Mensagem'}]
    b._budgeted_conversation=Mock(side_effect=[SimpleNamespace(text=goal(),finish_reason='stop'),
                                           SimpleNamespace(text='{"control":"c0"}',finish_reason='stop')])
    b._move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED',
        'own_cursor':{'window_position_verified':True,'physical_input_dispatched':False,'after':(999,944)}})
    b._execute_semantic_motor=Mock(side_effect=AssertionError('no app opening or physical motor'))
    monkeypatch.setattr(native,'same_geometry',Mock(return_value=not changed))
    focus=Mock(side_effect=[{'status':'TARGET_OBSERVED'},{'status':'EFFECT_VERIFIED','effect_verified':True,'focus_requested':True}])
    monkeypatch.setattr(native,'native_control',focus)
    monkeypatch.setattr(uia_control_executor,'last_input_snapshot',lambda:{'tick':1,'idle_ms':900})
    return b,focus

def test_integration_existing_window_focus_never_calls_legacy_motor(monkeypatch):
    from unittest.mock import Mock
    from adaptive_resource_controller import current_task_budget
    b,focus=integrated_bridge(monkeypatch)
    token=current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:r=b._send_command_impl('no chat gpt aberto no monitor 1 vá até a barra de chat e clique nela')
    finally:current_task_budget.reset(token)
    assert r['status']=='EFFECT_VERIFIED'
    assert r['situated_goal']['effect_verified'] and not r['situated_goal']['physical_input_dispatched']
    b._move_desktop_cursor.assert_called_once_with('point',(999,944))
    assert b._kernel.eye.scan_uia_properties.call_args.args==(10,)
    assert focus.call_count==2 and focus.call_args.kwargs['focus']
    b._execute_semantic_motor.assert_not_called()

def test_integration_changed_window_blocks_without_opening_app(monkeypatch):
    from unittest.mock import Mock
    from adaptive_resource_controller import current_task_budget
    b,focus=integrated_bridge(monkeypatch,changed=True)
    token=current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:r=b._send_command_impl('no chat gpt aberto no monitor 1 vá até a barra de chat e clique nela')
    finally:current_task_budget.reset(token)
    assert r['status']=='TARGET_CHANGED'
    b._move_desktop_cursor.assert_not_called()
    b._execute_semantic_motor.assert_not_called()
    focus.assert_not_called()


def test_interaction_translation_does_not_require_adapter_before_observation():
    w,m=fixture()
    plan=parse_goal(goal(action='interact_control',target='barra de chat',monitor=''),
                    'no chat gpt clique na barra de chat',w,m)
    assert plan['action']=='interact_control'
    row={'process_id':20,'is_enabled':True,'is_offscreen':False,'control_type':'EditControl','keyboard_focusable':True,'is_password':False,'value_readonly':False,
         'runtime_id':(1,2),'rect':(500,900,1500,990),'name':'Mensagem'}
    controls=candidates([row],w['w0'],m,'','interact_control')
    assert controls['c0']['type']=='EditControl'

def test_interact_goal_selects_field_then_focuses(monkeypatch):
    from unittest.mock import Mock
    from types import SimpleNamespace
    from adaptive_resource_controller import current_task_budget
    b,focus=integrated_bridge(monkeypatch)
    b._budgeted_conversation.side_effect=[
        SimpleNamespace(text=goal(action='interact_control',monitor=''),finish_reason='stop'),
        SimpleNamespace(text='{"control":"c0"}',finish_reason='stop')]
    token=current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:r=b._send_command_impl('no chat gpt clique na barra de chat')
    finally:current_task_budget.reset(token)
    assert r['status']=='EFFECT_VERIFIED' and r['situated_goal']['effect_verified']
    assert r['situated_goal']['expected_effect']=='keyboard_focus_on_observed_edit_control'
    b._execute_semantic_motor.assert_not_called()

def test_unsupported_semantic_classification_reports_stage_not_missing_capability(monkeypatch):
    from unittest.mock import Mock
    from types import SimpleNamespace
    from adaptive_resource_controller import current_task_budget
    b,focus=integrated_bridge(monkeypatch)
    b._budgeted_conversation.side_effect=[SimpleNamespace(text=goal('','','unsupported',''),finish_reason='stop')]
    token=current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:r=b._send_command_impl('no chat gpt clique na barra de chat')
    finally:current_task_budget.reset(token)
    assert r['situated_stage']=='INTENT' and r['semantic_action']=='unsupported'
    b._kernel.eye.scan_uia_properties.assert_not_called()
    focus.assert_not_called()


def test_entity_mentions_use_current_metadata_not_action_grammar():
    from situated_desktop_intent import mentioned_windows
    w,m=fixture()
    assert set(mentioned_windows('No ChatGPT clique na barra de chat',w))=={'w0','w1'}
    w['w1']['app']='Code.exe';w['w1']['product_labels']=['Visual Studio Code']
    assert set(mentioned_windows('No VS Code posicione o cursor no editor',w))=={'w1'}
    assert set(mentioned_windows('No ChatGPT e VS Code',w))=={'w0','w1'}

@pytest.mark.parametrize('initial',['{"action":"ambiguous","window":"","monitor":"","target":""}','not json'])
def test_recovery_uses_observed_controls_instead_of_abandoning_goal(monkeypatch,initial):
    from unittest.mock import Mock
    from types import SimpleNamespace
    from adaptive_resource_controller import current_task_budget
    b,focus=integrated_bridge(monkeypatch)
    snap=b._kernel.perceptual_present.snapshot.return_value
    snap['windows']=snap['windows'][:1]
    b._budgeted_conversation.side_effect=[
        SimpleNamespace(text=initial,finish_reason='stop'),
        SimpleNamespace(text=json.dumps(dict(action='interact_control',window='w0',monitor='',target='barra de chat',target_role='text_entry',control='c0')),finish_reason='stop')]
    token=current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:r=b._send_command_impl('No ChatGPT clique na barra de chat.')
    finally:current_task_budget.reset(token)
    assert r['status']=='EFFECT_VERIFIED'
    assert r['situated_goal']['translation']=='PERCEPTION_ASSISTED'
    assert b._budgeted_conversation.call_count==2
    b._kernel.eye.scan_uia_properties.assert_called_once()
    b._move_desktop_cursor.assert_called_once_with('point',(999,944))
    b._execute_semantic_motor.assert_not_called()

def test_ambiguous_window_identity_does_not_trigger_recovery(monkeypatch):
    from unittest.mock import Mock
    from types import SimpleNamespace
    from adaptive_resource_controller import current_task_budget
    b,focus=integrated_bridge(monkeypatch)
    b._budgeted_conversation.side_effect=[SimpleNamespace(text=goal('','','ambiguous',''),finish_reason='stop')]
    token=current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:r=b._send_command_impl('No ChatGPT clique na barra de chat.')
    finally:current_task_budget.reset(token)
    assert r['status']=='TARGET_REQUIRED'
    b._kernel.eye.scan_uia_properties.assert_not_called()
    b._move_desktop_cursor.assert_not_called()

def test_repair_cannot_invent_control_or_switch_window():
    from situated_desktop_intent import parse_repair
    w,m=fixture()
    row={'process_id':20,'is_enabled':True,'is_offscreen':False,'control_type':'EditControl','keyboard_focusable':True,'is_password':False,'value_readonly':False,
         'runtime_id':(1,2),'rect':(500,900,1500,990),'name':'Mensagem'}
    controls=candidates([row],w['w0'],m,'','interact_control')
    value=dict(action='move_to_control',window='w0',monitor='',target='campo de mensagem',target_role='text_entry',control='c0')
    text='No ChatGPT posicione seu cursor no campo de mensagem.'
    plan,control=parse_repair(json.dumps(value),text,'w0',w['w0'],m,controls)
    assert plan['action']=='move_to_control' and control['point']==(999,944)
    for change in (dict(control='c99'),dict(window='w1'),dict(action='no_action'),dict(target='senha'),dict(monitor='m1')):
        assert parse_repair(json.dumps({**value,**change}),text,'w0',w['w0'],m,controls)==(None,None)


@pytest.mark.parametrize('app',['ChatGPT.exe','Gemini.exe','MailClient.exe','UnknownEditor.exe'])
def test_same_abstract_text_entry_affordance_across_environments(app):
    w,m=fixture();w['w0']['app']=app
    rows=[
        {'process_id':20,'is_enabled':True,'is_offscreen':False,'runtime_id':(1,1),
         'control_type':'ButtonControl','name':'Pergunte ao assistente','rect':(500,400,600,430),
         'keyboard_focusable':True,'is_password':False,'value_readonly':None},
        {'process_id':20,'is_enabled':True,'is_offscreen':False,'runtime_id':(1,2),
         'control_type':'EditControl','name':'Digite aqui','rect':(500,900,1500,990),
         'keyboard_focusable':True,'is_password':False,'value_readonly':False}]
    controls=candidates(rows,w['w0'],m,'m0','move_to_control','text_entry')
    assert len(controls)==1
    assert controls['c0']['runtime_id']==(1,2)
    assert controls['c0']['point']==(999,944)
    all_controls=candidates(rows,w['w0'],m,'m0','interact_control')
    assert parse_control('{"control":"c0"}',all_controls,'text_entry') is None
    assert parse_control('{"control":"c1"}',all_controls,'text_entry')['runtime_id']==(1,2)


def test_untyped_target_cannot_be_executed():
    w,m=fixture()
    assert parse_goal('{"action":"move_to_control","window":"w0","monitor":"","target":"campo"}',
                      'mova seu cursor ao campo',w,m) is None


def test_text_entry_requires_observed_function():
    from control_affordance import text_entry_supported
    base={'keyboard_focusable':True,'is_password':False,'value_readonly':False}
    assert text_entry_supported({**base,'type':'DocumentControl'})
    assert not text_entry_supported({**base,'type':'DocumentControl','value_readonly':None})
    assert not text_entry_supported({**base,'type':'ButtonControl'})
    assert not text_entry_supported({**base,'type':'EditControl','is_password':True})
    assert not text_entry_supported({**base,'type':'EditControl','keyboard_focusable':None})
    assert not text_entry_supported({**base,'type':'EditControl','value_readonly':True})


def test_control_resolution_uses_current_unique_label_and_reports_gap():
    from situated_desktop_intent import control_resolution
    target={'target':'Maximizar','target_role':'button'}
    a={'name':'Maximizar','type':'ButtonControl','runtime_id':(1,), 'point':(20,20)}
    b={'name':'Minimizar','type':'ButtonControl','runtime_id':(2,), 'point':(40,20)}
    r=control_resolution(target,{'c0':a,'c1':b})
    assert r['method']=='UIA_EXACT_LABEL' and r['control']['exact_label']=='Maximizar'
    assert not r['frame'].missing and r['frame'].postconditions==('current_control_revalidated',)
    r=control_resolution(target,{'c0':a,'c1':{**a,'runtime_id':(3,)}})
    assert r['method']=='LLM_CONTROL_SELECTION' and r['frame'].missing==('control_identity',)
    assert control_resolution(target,{})['method']=='VLM'


@pytest.mark.parametrize("requested", ["focus_field", "interact_control"])
def test_move_only_cannot_be_upgraded_by_model(monkeypatch, requested):
    from adaptive_resource_controller import current_task_budget
    from types import SimpleNamespace
    from unittest.mock import Mock
    bridge, focus = integrated_bridge(monkeypatch)
    bridge._budgeted_conversation.side_effect = [
        SimpleNamespace(text=goal(action=requested),finish_reason='stop')]
    token = current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:
        result = bridge._translate_desktop_goal("No ChatGPT posicione o cursor na barra de chat")
    finally:
        current_task_budget.reset(token)
    assert result['code'] == 'INTENT_EFFECT_UNCONFIRMED'
    bridge._move_desktop_cursor.assert_not_called()
    focus.assert_not_called()


@pytest.mark.parametrize("failure", ["missing", "wrong_point", "physical", "chat_changed"])
def test_invalid_arrival_never_advances_to_focus(monkeypatch, failure):
    from adaptive_resource_controller import current_task_budget
    from unittest.mock import Mock
    bridge, focus = integrated_bridge(monkeypatch)
    movement = bridge._move_desktop_cursor.return_value
    if failure == 'missing':
        del movement['own_cursor']
    elif failure == 'wrong_point':
        movement['own_cursor']['after'] = (1000,944)
    elif failure == 'physical':
        movement['own_cursor']['physical_input_dispatched'] = True
    else:
        def switch(*args):
            bridge._active_workspace_chat = 'other'
            return movement
        bridge._move_desktop_cursor.side_effect = switch
    token = current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:
        result = bridge._translate_desktop_goal('No ChatGPT clique na barra de chat')
    finally:
        current_task_budget.reset(token)
    bridge._move_desktop_cursor.assert_called_once()
    if failure == 'chat_changed':
        assert result['status'] == 'TARGET_CHANGED' and result['code'] == 'DELIBERATION_SCOPE_CHANGED'
    else:
        assert result['status'] == 'GOAL_UNVERIFIED'
    assert not result['dispatched']
    assert focus.call_count == 1 and not focus.call_args.kwargs.get('focus')


def test_exact_label_to_observed_marker_without_second_inference(monkeypatch):
    from adaptive_resource_controller import current_task_budget
    from execution_authority import command_authority
    from types import SimpleNamespace
    from unittest.mock import Mock
    from test_p59_global_proprioception import make
    bridge, native = integrated_bridge(monkeypatch)
    registry, _, _ = make()
    registry.sample()
    bridge._global_proprioception = registry
    bridge._budgeted_conversation.side_effect = [SimpleNamespace(
        text=goal(action='move_to_control', target='Mensagem'),finish_reason='stop')]
    native.side_effect = [{'status':'TARGET_OBSERVED'}, {'status':'TARGET_OBSERVED'}]
    del bridge._move_desktop_cursor
    # Only the window host is simulated. Use the actual trajectory and receipt.
    def run(gesture, destination, origin, cancel, deadline):
        assert gesture == 'point'
        path, monitor = plan_point_path(registry.snapshot()['monitors'], origin, destination)
        return dict(status='PATH_OBSERVED',trajectory=path,
                    expected_position=path[-1],target_monitor=monitor)
    bridge._desktop_own_cursor = SimpleNamespace(run=run)
    token = current_task_budget.set(Mock(deadline_monotonic=10**12))
    try:
        result = command_authority(bridge._translate_desktop_goal)('No ChatGPT mova o cursor para Mensagem')
    finally:
        current_task_budget.reset(token)
    assert result['status'] == 'EFFECT_VERIFIED', result
    assert result['situated_goal']['control_resolution'] == 'UIA_EXACT_LABEL'
    assert result['situated_goal']['position_verified']
    assert not result['situated_goal']['goal_verified']
    assert bridge._budgeted_conversation.call_count == 1
    assert native.call_count == 2
    assert bridge._own_pointer_position == (999,944)
    bridge._execute_semantic_motor.assert_not_called()
