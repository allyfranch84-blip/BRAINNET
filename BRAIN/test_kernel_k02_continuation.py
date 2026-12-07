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
    def native_click(*args,**kwargs):
        bind(grant)
        grant.claim_native('pointer_job_start','tab',payload(grant,mode='pointer_path',points=[[10,10],[20,20]]))
        grant.claim_native('pointer_job_start','tab',payload(grant,mode='pointer_event',gesture='click_esquerdo',x=20,y=20,expected_link=DEST))
        assert grant.note_native_click_dispatch('tab',URL,2,DEST,2)
        return {'status':'BROWSER_REQUESTED'}
    click=Mock(side_effect=native_click)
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


def test_navigation_without_native_dispatch_is_not_success(grant,monkeypatch):
    import browser_link_grounding as links
    b,p,host=fixture(grant)
    monkeypatch.setattr(links,'resolve_visible_link',Mock(return_value={'status':'OBSERVED','target':TARGET}))
    monkeypatch.setattr(links,'click_observed_link',Mock(return_value={'status':'OBSERVED'}))
    host.call.return_value={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':'tab','generation':3,
                            'url':DEST,'status':'LOADED'}
    result=follow_verified_result(b,p,CTX,{'value':1,'rank_scope':'all'},grant)
    assert not result['destination_verified']
    assert result['code']=='DISPATCH_UNCONFIRMED'

class Host:
    """Native boundary controlled fake; real resolver, plan, grant, motor adapter."""
    active='tab'
    def __init__(self):
        self.context={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':'tab',
                      'url':URL,'generation':2,'status':'LOADED'}
        self.mode=None;self.effects=[];self.last=None
    def call(self,action,key=None,payload=None):
        if action=='active_context':return dict(self.context)
        assert key=='tab'
        if action=='local_motor_start':
            self.mode=payload['mode']
            return {'ok':True,'request_id':'local'}
        if action=='local_motor_poll':
            if self.mode=='link_probe':
                row={'url':DEST,'label':'Fixture','box':[10,10,30,30],'point':[20,20],
                     'same_tab':True,'sponsored':False,'structural_role':'heading_link'}
                return {'ok':True,'status':'OBSERVED','links':[row],'scroll':[0,0]}
            assert self.mode=='viewport'
            return {'ok':True,'status':'OBSERVED','url':URL,'width':100,'height':100}
        if action=='pointer_job_start':
            g=capture_native_authority(action,key,payload)
            self.effects.append(payload['mode'])
            self.last=payload
            if payload['mode']=='pointer_event':
                assert g.note_native_click_dispatch(key,URL,2,DEST,2)
                self.context.update(url=DEST,generation=3)
            return {'ok':True,'request_id':'pointer'}
        if action=='pointer_job_poll':
            if self.last['mode']=='pointer_path':
                return {'ok':True,'status':'PATH_OBSERVED','trajectory':self.last['points']}
            return {'ok':True,'status':'EVENT_DISPATCHED'}
        raise AssertionError(action)

def automatic_fixture():
    from browser_goal_planner import BrowserGoalTracker
    from browser_task_plan import begin_grounded_search
    from situated_web_intent import internal_browser_sequence
    host=Host();tracker=BrowserGoalTracker()
    bridge=NS(_active_workspace_chat='chat',_embedded_browser=host,_browser_goal_tracker=tracker,
              _browser_goal_sequence=None)
    initial={**CTX,'generation':1,'url':'https://example.net/'}
    budget=NS(check_active=lambda:None)
    def navigate(url,*,goal,semantic_context,complete_discovery,reserved_tab_id):
        assert url==URL and reserved_tab_id.startswith('web-')
        tracker.request(goal,'NAVIGATE_ACTIVE',tab_id='tab',previous_generation=1)
        return {'status':'BROWSER_REQUESTED','reply':'Pesquisa solicitada.'}
    bridge._contextual_site_navigation=navigate
    @command_authority
    def start():
        parsed=internal_browser_sequence('abra o navegador e pesquise fixture, clique no primeiro link')
        return begin_grounded_search(bridge,parsed,initial,budget,automatic=True)
    result=start()
    assert result['task_plan']['continuation']=='AUTOMATIC_SCOPED'
    return bridge,tracker,host

def wait_worker(bridge):
    lock=bridge._browser_task_worker_lock
    assert lock.acquire(timeout=4)
    lock.release()

def test_real_plan_worker_after_command_without_new_instruction():
    b,t,host=automatic_fixture()
    assert host.effects==[]
    t.observe('status','tab',{'ok':True,'visible':True,'status':'LOADED','url':URL,'generation':2})
    wait_worker(b)
    assert host.effects==['pointer_path','pointer_event']
    assert b._browser_task_progress['status']=='PLAN_COMPLETED'
    assert b._browser_task_plan is None

def test_worker_cancel_before_receipt():
    b,t,host=automatic_fixture()
    cancel_browser_task(b)
    t.observe('status','tab',{'ok':True,'visible':True,'status':'LOADED','url':URL,'generation':2})
    wait_worker(b)
    assert host.effects==[]
    assert b._browser_task_progress['status']=='CANCELLED_OR_EXPIRED'

def test_worker_cannot_follow_wrong_document():
    b,t,host=automatic_fixture()
    host.context['generation']=3
    t.observe('status','tab',{'ok':True,'visible':True,'status':'LOADED','url':URL,'generation':2})
    wait_worker(b)
    assert host.effects==[]
    assert b._browser_task_progress['status']=='TARGET_CHANGED'

def test_pointer_job_records_dispatch_not_only_claim(grant):
    from browser_pointer_gesture import PointerJob
    bind(grant)
    grant.claim_native('pointer_job_start','tab',payload(grant,mode='pointer_path',points=[[10,10],[20,20]]))
    grant.claim_native('pointer_job_start','tab',payload(grant,mode='pointer_event',gesture='click_esquerdo',x=20,y=20,expected_link=DEST))
    job=object.__new__(PointerJob)
    job.command_authority=grant;job.mode='pointer_event';job.expected_link=DEST
    job.expected_field=None;job.allow_expected_popup=False;job.expected_sponsored=False
    job.points=[[20,20]];job.width=100;job.height=100;job.url=URL;job.generation=2;job.key='tab'
    job.tasks=[];job.dispatched=0;job.event_checked=True;job.current=lambda:True
    job.core=Mock();job.events=[{'type':'mousePressed'},{'type':'mouseReleased'}]
    job.finish=Mock()
    assert not grant.click_dispatch_observed()
    job.tick()
    assert grant.click_dispatch_observed()
    assert job.core.CallDevToolsProtocolMethodAsync.call_count==2
