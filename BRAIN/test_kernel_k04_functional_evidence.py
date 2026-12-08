"""K04 functional contracts with synthetic page observations, no live sites."""
import time
from threading import Event
from unittest.mock import Mock
import pytest
from execution_authority import authorization_scope
from control_affordance import field_function,functional_target_evidence,interface_hypothesis
from browser_composer_goal import BrowserComposerGoal,write_text_to_focused_field,submit_verified_draft

CTX={'kind':'NATIVE_TAB','status':'LOADED','tab_id':'tab','url':'https://example.org/','generation':1}
ROW={'id':1,'kind':'editable','role':'textbox','label':'Message','placeholder':'','multiline':True,
     'box':[10,20,300,80],'point':[100,50],
     'structure':{'form_role':'','editable_count':None,'conversation_log':True,'busy':False},
     'nearby_controls':[{'role':'button','label':'Send message'}]}
def scene(*rows):
    return {'ok':True,'status':'OBSERVED','width':800,'height':600,'fields':list(rows)}
def row(**change):
    return {**ROW,**change}
def active(field=ROW):
    return {'ok':True,'status':'OBSERVED','focused':True,'field':field,'empty':True,'editor_state':'EMPTY'}
def budget():
    return Mock(deadline_monotonic=time.monotonic()+20,cancellation_event=Event())

def test_single_contact_form_not_chat():
    contact=row(structure={'form_role':'form','editable_count':1,'conversation_log':False,'busy':False})
    assert field_function(contact,scene(contact))['concept']=='form_field'

def test_generic_submit_is_not_send_evidence():
    generic=row(structure={'busy':False},nearby_controls=[{'role':'button','label':'Submit'}])
    assert field_function(generic,scene(generic))['concept']=='text_entry'

@pytest.mark.parametrize('fields,status',[
    ([ROW],'SUPPORTED'),
    ([row(kind='search')],'TARGET_CHANGED_OR_AMBIGUOUS'),
    ([row(structure={'form_role':'form','editable_count':1,'conversation_log':False,'busy':False})],'FUNCTION_CHANGED'),
    ([row(structure={**ROW['structure'],'busy':True})],'BUSY'),
    ([row(structure={**ROW['structure'],'busy':None})],'READINESS_UNCONFIRMED'),
    ([ROW,ROW],'TARGET_CHANGED_OR_AMBIGUOUS'),
])
def test_fresh_functional_evidence(fields,status):
    r=functional_target_evidence(ROW,scene(*fields),'message_composer')
    assert r['status']==status and not r['action_authorized']

def test_label_does_not_override_function():
    search=row(kind='search')
    g=BrowserComposerGoal('',CTX,memory=None,infer=None,launch=None,deadline=20,
        cancelled=Event(),clock=lambda:0,reference='Message',concept='message_composer')
    host=Mock()
    result=g.step(CTX,host,Mock(return_value=scene(search)))
    assert result['stage']=='COMPOSER_UNCONFIRMED'
    assert result['field_semantic_status']=='FUNCTION_CONFLICT'
    host.call.assert_not_called()

def test_busy_field_not_focused():
    busy=row(structure={**ROW['structure'],'busy':True})
    g=BrowserComposerGoal('',CTX,memory=None,infer=None,launch=None,deadline=20,
        cancelled=Event(),clock=lambda:0,reference=None,concept='message_composer')
    host=Mock()
    result=g.step(CTX,host,Mock(return_value=scene(busy)))
    assert result['stage']=='COMPOSER_UNCONFIRMED'
    host.call.assert_not_called()

@pytest.mark.parametrize('fresh',[scene(row(kind='search')),scene(row(structure={**ROW['structure'],'busy':True})),scene(ROW,ROW)])
def test_functional_write_blocks_stale_or_busy_target(fresh):
    b=budget();op=Mock(side_effect=[active(),fresh])
    with authorization_scope(b.cancellation_event):
        result=write_text_to_focused_field(Mock(),CTX,'fixture',budget=b,operation=op,
                                          expected_field=ROW,expected_concept='message_composer')
    assert result['status']=='TARGET_REQUIRED'
    assert [c.args[2] for c in op.call_args_list]==['field_active','field_probe']

def test_functional_write_readback():
    b=budget();op=Mock(side_effect=[active(),scene(ROW),
        {'ok':True,'status':'OBSERVED','field_match':True,'written':True},
        {'ok':True,'status':'OBSERVED','field_match':True,'focused':True,'exact':True}])
    with authorization_scope(b.cancellation_event):
        result=write_text_to_focused_field(Mock(),CTX,'fixture',budget=b,operation=op,
                                          expected_field=ROW,expected_concept='message_composer')
    assert result['composition_receipt']['exact'] is True
    assert [c.args[2] for c in op.call_args_list]==['field_active','field_probe','field_write','field_verify']

def test_submit_rechecks_function_before_effect():
    b=budget();op=Mock(return_value=scene(row(structure={'form_role':'form','editable_count':1,'conversation_log':False,'busy':False})))
    with authorization_scope(b.cancellation_event):
        result=submit_verified_draft(Mock(),CTX,{'field':ROW,'text':'fixture'},'send',budget=b,operation=op)
    assert result['status']=='TARGET_REQUIRED'
    assert [c.args[2] for c in op.call_args_list]==['field_probe']

def test_submit_one_attempt_and_readback_not_delivery():
    b=budget();op=Mock(side_effect=[scene(ROW),
        {'ok':True,'dispatch_confirmed':True,'method':'DOM_SEND_CONTROL'},
        {'ok':True,'field_match':True,'editor_cleared':True}])
    with authorization_scope(b.cancellation_event):
        result=submit_verified_draft(Mock(),CTX,{'field':ROW,'text':'fixture'},'send',budget=b,operation=op)
    assert result['status']=='EFFECT_VERIFIED'
    assert result['submission_receipt']['delivery_verified'] is False
    assert [c.args[2] for c in op.call_args_list]==['field_probe','field_submit','field_submit_verify']

def test_scene_readiness_is_not_authority():
    s=interface_hypothesis(scene(ROW))
    assert s['fields'][0]['readiness']=='AVAILABLE'
    assert s['action_authorized'] is False and s['function_verified'] is False


def test_probe_script_contains_no_editor_value_or_effect_paths():
    from browser_composer_goal import field_script
    script=field_script('field_probe',CTX['url'],{'mode':'field_write','url':'https://other.example/'})
    for forbidden in ('e.value','execCommand','button.click()','dispatchEvent','editorState('):
        assert forbidden not in script
    assert '"mode": "field_probe"' in script and '"url": "'+CTX['url']+'"' in script

def test_effect_scripts_still_contain_independent_guards():
    from browser_composer_goal import field_script
    hit=field_script('field_hit',CTX['url'],{})
    write=field_script('field_write',CTX['url'],{})
    assert '!row.structure.busy' in hit
    assert "reason:'CONTROL_BUSY'" in write
    assert "document.execCommand('insertText'" in write
    assert "editor_state!=='EMPTY'" in write

def test_generated_field_scripts_are_valid_javascript(tmp_path):
    import shutil
    import subprocess
    from browser_composer_goal import field_script
    node=shutil.which('node')
    if not node:pytest.skip('Node unavailable for syntax check')
    for mode in ('field_probe','field_hit','field_active','field_write','field_verify','field_submit','field_enter','field_submit_verify'):
        path=tmp_path/(mode+'.js')
        path.write_text(field_script(mode,CTX['url'],{}),encoding='utf-8')
        subprocess.run([node,'--check',str(path)],check=True,capture_output=True)


@pytest.mark.parametrize('boundary',['start','poll'])
def test_local_adapter_checks_task_after_native_return(boundary):
    from adaptive_resource_controller import SharedTaskBudget, ExecutionLimits, BudgetExhausted
    from browser_local_motor import run_local_operation
    cancel=Event()
    b=SharedTaskBudget('native-fixture','BALANCED',time.monotonic()+60,cancel,
                       ExecutionLimits(1,0,0,0))
    host=Mock()
    def call(action,*args):
        if action=='local_motor_start':
            if boundary=='start':cancel.set()
            return {'ok':True,'request_id':'fixture'}
        assert action=='local_motor_poll'
        cancel.set()
        return {'ok':True,'status':'OBSERVED','fixture':'late evidence'}
    host.call.side_effect=call
    with pytest.raises(BudgetExhausted):
        run_local_operation(host,CTX,'field_probe',budget=b)
    assert host.call.call_count==(1 if boundary=='start' else 2)


@pytest.mark.parametrize('boundary',['start','poll'])
def test_local_adapter_discards_late_native_receipt_without_budget(boundary,monkeypatch):
    import browser_local_motor as motor
    now=[10.]
    monkeypatch.setattr(motor.time,'monotonic',lambda:now[0])
    host=Mock()
    def call(action,*args):
        if action=='local_motor_start':
            if boundary=='start':now[0]=18.
            return {'ok':True,'request_id':'fixture'}
        assert action=='local_motor_poll'
        now[0]=18.
        return {'ok':True,'status':'OBSERVED','fixture':'late evidence'}
    host.call.side_effect=call
    assert motor.run_local_operation(host,CTX,'field_probe')=={'ok':False,'status':'TIMEOUT'}
    assert host.call.call_count==(1 if boundary=='start' else 2)
