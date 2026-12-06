"""Fixed synthetic integration checks on the loaded Kernel class.

Never instantiate a live bridge, read the real browser, use user files,
patch global functions, run shell commands or submit a real web action.
The fixture implements the host protocol and rejects every unlisted action.
"""
from copy import deepcopy
from threading import Event
from types import SimpleNamespace
import time

TAB='web-'+'a'*32
SOURCE='https://search.example.org/'
TARGET='https://service.example.org/'
CONTEXT={'kind':'NATIVE_TAB','tab_id':TAB,'url':SOURCE,'generation':1,'status':'LOADED'}

def require(condition):
    if not condition:raise AssertionError('synthetic contract mismatch')

class FixtureHost:
    def __init__(self):
        self.active=TAB
        self.context=dict(CONTEXT)
        self.row={'url':TARGET,'label':'Synthetic result','box':[10,100,310,140],
                  'point':[160,120],'sponsored':True,'same_tab':True}
        self.probes=0
        self.clicks=0
        self.last=None
        self.pending=None

    def call(self,action,key=None,payload=None):
        if action=='active_context':
            return {'ok':True,'scope':'INTERNAL_BROWSER',**self.context}
        require(key==TAB and isinstance(payload,dict))
        require(payload.get('expected_url')==self.context['url'])
        require(payload.get('expected_generation')==self.context['generation'])
        if action=='local_motor_start':
            require(payload['mode'] in ('link_probe','viewport'))
            self.pending=payload['mode']
            return {'ok':True,'request_id':'local'}
        if action=='local_motor_poll':
            require(payload['request_id']=='local')
            if self.pending=='link_probe':
                self.probes+=1
                return {'ok':True,'status':'OBSERVED','scroll':[0,0],
                        'links':[deepcopy(self.row)],'can_scroll_down':False}
            require(self.pending=='viewport')
            return {'ok':True,'url':SOURCE,'width':800,'height':600}
        if action=='pointer_job_start':
            self.last=deepcopy({k:v for k,v in payload.items() if k!='cancel_event'})
            if payload['mode']=='pointer_path':
                self.pending='path'
            else:
                require(payload['mode']=='pointer_event')
                require(payload['gesture']=='click_esquerdo')
                require(payload['expected_link']==TARGET)
                require(payload['expected_sponsored'] is True)
                self.pending='event'
                self.clicks+=1
            return {'ok':True,'request_id':'pointer'}
        if action=='pointer_job_poll':
            require(payload['request_id']=='pointer')
            if self.pending=='path':
                return {'ok':True,'status':'PATH_OBSERVED','trajectory':self.last['points']}
            require(self.pending=='event')
            return {'ok':True,'status':'EVENT_DISPATCHED'}
        raise AssertionError('fixture rejected unknown host operation')

class FixtureBridge:
    def __init__(self,bridge_type):
        from types import MethodType
        self._embedded_browser=FixtureHost()
        self._active_workspace_chat='synthetic-test-chat'
        self._browser_scope_hint=None
        self._pending_response_choice=None
        for name in ('_situated_web_request','_resolve_response_choice','_send_command_impl'):
            setattr(self,name,MethodType(getattr(bridge_type,name),self))

    def _budgeted_conversation(self,*args,**kwargs):
        raise AssertionError('unexpected model call')

def run(bridge_type):
    from adaptive_resource_controller import current_task_budget
    from execution_authority import authorization_scope
    # The ContextVar belongs to the loaded implementation (including __main__).
    from types import SimpleNamespace
    shell_var=bridge_type._situated_web_request.__globals__['_shell_browser_for_command']
    rows=[]
    def exercise(case):
        b=FixtureBridge(bridge_type)
        h=b._embedded_browser
        r=b._situated_web_request('clique no primeiro link')
        require(r['status']=='RESPONSE_CHOICE_REQUIRED')
        choice=r['response_choice']
        require([o['id'] for o in choice['options']]==['sim','nao'])
        require(h.probes==2 and h.clicks==0)
        ident=choice['id']
        if case=='offer':
            return
        if case=='changed_target':h.row['label']='Other result'
        if case=='changed_page':h.context['generation']+=1
        if case=='changed_chat':b._active_workspace_chat='other'
        if case=='expired':b._pending_response_choice['expires']=time.monotonic()-1
        if case=='cancel':
            r=b._send_command_impl('/decisao '+ident+' nao')
            require(r['status']=='CANCELLED' and h.clicks==0)
        elif case=='stale_id':
            r=b._send_command_impl('/decisao '+'0'*32+' sim')
            require(r['status']=='TARGET_REQUIRED' and h.clicks==0)
            return
        else:
            r=b._send_command_impl('pode clicar' if case=='text_yes' else '/decisao '+ident+' sim')
            if case in ('text_yes','button_yes','replay'):
                require(r['status']=='BROWSER_REQUESTED' and h.clicks==1)
                require(r['choice_receipt']['consumed'] is True and h.probes==4)
            else:
                require(r['status']=='TARGET_CHANGED' and h.clicks==0)
        require(b._pending_response_choice is None)
        if case=='replay':
            r=b._send_command_impl('/decisao '+ident+' sim')
            require(r['status']=='TARGET_REQUIRED' and h.clicks==1)

    for case in ('offer','button_yes','text_yes','cancel','replay','changed_target','changed_page','changed_chat','expired','stale_id'):
        started=time.perf_counter()
        cancel=Event()
        def check():
            require(not cancel.is_set() and time.monotonic()<budget.deadline_monotonic)
        budget=SimpleNamespace(check_active=check,deadline_monotonic=time.monotonic()+3,cancellation_event=cancel)
        bt=current_task_budget.set(budget)
        st=shell_var.set({'tab_id':TAB,'local_start':False})
        try:
            # Only the synthetic host can receive the operations in this test.
            with authorization_scope(cancel):exercise(case)
            status='PASS'
        except Exception as exc:
            status='FAIL'
            rows.append({'case':case,'status':status,'error':type(exc).__name__,
                         'elapsed_ms':round((time.perf_counter()-started)*1000,2)})
            continue
        finally:
            cancel.set()
            shell_var.reset(st)
            current_task_budget.reset(bt)
        rows.append({'case':case,'status':status,'elapsed_ms':round((time.perf_counter()-started)*1000,2)})
    from test_functional_field import test_field_functions,test_reference_separates_function_and_label
    for case,fn in (('functional_transfer',test_field_functions),('functional_reference',test_reference_separates_function_and_label)):
        started=time.perf_counter()
        try:
            fn()
            row={'case':case,'status':'PASS'}
        except Exception as exc:
            row={'case':case,'status':'FAIL','error':type(exc).__name__}
        row['elapsed_ms']=round((time.perf_counter()-started)*1000,2)
        rows.append(row)
    passed=sum(r['status']=='PASS' for r in rows)
    return {'status':'PASS_SIMULATED' if passed==len(rows) else 'FAIL',
            'suite':'response_choice_and_functional_fields_v2','passed':passed,'total':len(rows),
            'results':rows,'real_browser_tested':False,'real_actions_executed':False}
