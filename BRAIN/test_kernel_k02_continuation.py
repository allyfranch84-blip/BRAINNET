"""Real central authority and native ingress; fake observations/effects only."""
import threading
import time
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from execution_authority import (command_authority,issue_browser_result_grant,browser_result_scope,
    require_action_allowed,revoke_all_commands,authorization_scope)
from native_browser_authority import capture_native_authority,native_authority_live
from browser_task_continuation import follow_verified_result
from browser_task_plan import cancel_browser_task

URL='https://www.google.com/search?q=fixture'
DEST='https://example.org/'
CTX={'kind':'NATIVE_TAB','status':'LOADED','url':URL,'generation':2,'tab_id':'tab'}
TARGET={'url':DEST,'href':DEST,'label':'Fixture','box':[10,10,30,30],'point':[20,20],'sponsored':False,'new_tab':False}
POINT={'x':20,'y':20,'width':100,'height':100}

@command_authority
def issue():
    return issue_browser_result_grant('task','chat','tab',URL,1,'all')

@pytest.fixture
def grant():
    g=issue()
    try:yield g
    finally:g.revoke()

def payload(g,**extra):
    return {'expected_url':URL,'expected_generation':2,'cancel_event':g.cancellation_event,
            'width':100,'height':100,**extra}

def bind(g):
    g.bind(CTX,TARGET,POINT)

def test_survives_command_but_not_generic_authority(grant):
    assert grant.live()
    with browser_result_scope(grant):
        with pytest.raises(PermissionError):require_action_allowed('EXECUTE')
        with pytest.raises(PermissionError):require_action_allowed('MOVE_CURSOR')
        with pytest.raises(PermissionError):capture_native_authority('local_motor_start','tab',{'mode':'field_write'})

def test_fake_token_cannot_issue():
    with authorization_scope(threading.Event()),pytest.raises(PermissionError):
        issue_browser_result_grant('task','chat','tab',URL,1,'all')

def test_single_path_and_click(grant):
    bind(grant)
    path=payload(grant,mode='pointer_path',points=[[10,10],[20,20]])
    event=payload(grant,mode='pointer_event',gesture='click_esquerdo',x=20,y=20,expected_link=DEST)
    with browser_result_scope(grant):
        assert capture_native_authority('pointer_job_start','tab',path) is grant
        with pytest.raises(PermissionError):capture_native_authority('pointer_job_start','tab',path)
        assert capture_native_authority('pointer_job_start','tab',event) is grant
        with pytest.raises(PermissionError):capture_native_authority('pointer_job_start','tab',event)

@pytest.mark.parametrize('change',[{'tab_id':'other'},{'generation':False},{'url':'https://example.net/'}])
def test_context_mismatch(grant,change):
    with pytest.raises(PermissionError):grant.bind({**CTX,**change},TARGET,POINT)

@pytest.mark.parametrize('change',[{'sponsored':True},{'new_tab':True},{'href':'https://example.net/'}])
def test_target_mismatch(grant,change):
    with pytest.raises(PermissionError):grant.bind(CTX,{**TARGET,**change},POINT)

def test_wrong_native_scope(grant):
    bind(grant)
    with browser_result_scope(grant):
        for key,data in [('other',payload(grant,mode='pointer_path',points=[[10,10],[20,20]])),
                         ('tab',payload(grant,mode='pointer_path',points=[[10,10],[21,20]])),
                         ('tab',payload(grant,mode='pointer_event',gesture='click_esquerdo',x=20,y=20,expected_link=DEST))]:
            with pytest.raises(PermissionError):capture_native_authority('pointer_job_start',key,data)

def test_revoke_and_expiration(grant):
    assert native_authority_live(grant)
    revoke_all_commands()
    assert not native_authority_live(grant)
    with pytest.raises(PermissionError):
        with browser_result_scope(grant):pass
    g=issue()
    try:
        g.deadline_monotonic=time.monotonic()-1
        assert not native_authority_live(g)
    finally:g.revoke()

def fixture(g):
    p={'task_id':'task','tracker':object(),'grant':g}
    host=Mock()
    b=NS(_browser_task_plan=p,_active_workspace_chat='chat',_browser_goal_tracker=p['tracker'],_embedded_browser=host)
    return b,p,host

@pytest.mark.parametrize('status,expected',[('LOADED',True),('NAVIGATION_FAILED',False)])
def test_destination_evidence(grant,monkeypatch,status,expected):
    import browser_link_grounding as links
    b,p,host=fixture(grant)
    monkeypatch.setattr(links,'resolve_visible_link',Mock(return_value={'status':'OBSERVED','target':TARGET}))
    click=Mock(return_value={'status':'BROWSER_REQUESTED'})
    monkeypatch.setattr(links,'click_observed_link',click)
    host.call.return_value={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':'tab','generation':3,
                            'url':DEST,'status':status}
    if not expected:host.call.return_value['tab_id']='other'
    result=follow_verified_result(b,p,CTX,{'value':1,'rank_scope':'all'},grant)
    assert result['destination_verified'] is expected
    click.assert_called_once()

def test_cancel_plan_revokes_grant(grant):
    b,p,host=fixture(grant)
    cancel_browser_task(b)
    assert not grant.live()
    assert b._browser_task_plan is None
