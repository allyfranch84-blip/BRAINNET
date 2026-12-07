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
    from test_functional_field import test_field_functions,test_reference_separates_function_and_label,test_empty_conversation_interface
    from test_p623_situated_visual import test_structural_composer,test_observed_drawing
    for case,fn in (('functional_transfer',test_field_functions),('functional_reference',test_reference_separates_function_and_label),('empty_chat_interface',test_empty_conversation_interface),('p623_composer',test_structural_composer),('p623_drawing',test_observed_drawing),('p623_contextual_focus',lambda:test_contextual_focus(bridge_type)),('p623_submission',lambda:test_message_submission(bridge_type)),('p624_dialogue',lambda:test_dialogue_context(bridge_type)),('p625_plan_contract',test_pragmatic_plan_contract),('p626_deliberation',test_deliberation_contract),('p626_typed_queue',test_typed_queue),('cog01_visual_source',test_cog01_visual_source),('cog01_long_source',test_cog01_long_source),('cog02_working_context',test_cog02_working_context),('cog02_durable_context',test_cog02_durable_context),('ac01_concept_acquisition',test_ac01_concept_acquisition),('ac02_planned_research',test_ac02_planned_research),('ac02b_identity',test_ac02b_identity),('oc01_cognitive_trace',test_oc01_cognitive_trace),('ac03_integrated_association',test_ac03_integrated_association),('d2_neural_relation',test_d2_neural_relation)):
        started=time.perf_counter()
        try:
            diagnostic=fn()
            row={'case':case,'status':'PASS'}
            if case=='cog02_working_context' and isinstance(diagnostic,dict):row['retention']=diagnostic
        except Exception as exc:
            row={'case':case,'status':'FAIL','error':type(exc).__name__}
        row['elapsed_ms']=round((time.perf_counter()-started)*1000,2)
        rows.append(row)
    passed=sum(r['status']=='PASS' for r in rows)
    return {'status':'PASS_SIMULATED' if passed==len(rows) else 'FAIL',
            'suite':'response_choice_and_functional_fields_v2','passed':passed,'total':len(rows),
            'results':rows,'real_browser_tested':False,'real_actions_executed':False,
            'functional_challenge':functional_challenge(bridge_type)}


class FieldFixtureHost:
    """Synthetic protocol only; state changes are checked against an independent fixture target."""
    def __init__(self,domain,fields,correct_id):
        self.active=TAB
        self.context={**CONTEXT,'url':'https://'+domain+'.example.org/'}
        self.fields=deepcopy(fields)
        self.correct_id=correct_id
        self.focused=None
        self.clicks=0
        self.writes=0
        self.draft=''
        self.pending=None
        self.args={}
        self.path=[]
    def call(self,action,key=None,payload=None):
        if action=='active_context':
            return {'ok':True,'scope':'INTERNAL_BROWSER',**self.context}
        require(key==TAB and isinstance(payload,dict))
        require(payload.get('expected_url')==self.context['url'])
        require(payload.get('expected_generation')==self.context['generation'])
        if action=='local_motor_start':
            require(payload['mode'] in ('field_probe','field_hit','field_active','field_write','field_verify'))
            self.pending=payload['mode'];self.args=payload
            return {'ok':True,'request_id':'field'}
        if action=='local_motor_poll':
            require(payload['request_id']=='field')
            mode=self.pending;args=self.args
            base={'ok':True,'status':'OBSERVED','url':self.context['url'],'width':800,'height':600}
            if mode=='field_probe':
                return {**base,'fields':deepcopy(self.fields)}
            if mode=='field_hit':
                row=args.get('field')
                match=row in self.fields and row['point']==[args['x'],args['y']]
                return {**base,'field_match':match,'focused':match and self.focused==row['id']}
            row=next((r for r in self.fields if r['id']==self.focused),None)
            if mode=='field_active':
                return {**base,'focused':row is not None,'field':deepcopy(row),'empty':not self.draft}
            require(row is not None and args.get('field')==row)
            if mode=='field_write':
                require(self.focused==self.correct_id and not self.draft)
                self.draft=args['text'];self.writes+=1
                return {**base,'field_match':True,'written':True}
            require(mode=='field_verify')
            return {**base,'field_match':True,'focused':True,'exact':self.draft==args['text']}
        if action=='pointer_job_start':
            if payload['mode']=='pointer_path':
                self.pending='path';self.path=deepcopy(payload['points'])
            else:
                require(payload['mode']=='pointer_event' and payload['gesture']=='click_esquerdo')
                row=payload.get('expected_field')
                require(row in self.fields and row['id']==self.correct_id)
                require(row['point']==[payload['x'],payload['y']])
                self.clicks+=1;self.focused=row['id'];self.pending='event'
            return {'ok':True,'request_id':'pointer'}
        if action=='pointer_job_poll':
            require(payload['request_id']=='pointer')
            if self.pending=='path':
                return {'ok':True,'status':'PATH_OBSERVED','trajectory':self.path}
            require(self.pending=='event')
            return {'ok':True,'status':'EVENT_DISPATCHED'}
        raise AssertionError('unexpected fixture operation')

def functional_challenge(bridge_type):
    """Report capability gaps, not expected failures masquerading as achievements."""
    from adaptive_resource_controller import current_task_budget
    from execution_authority import authorization_scope
    from browser_composer_goal import ComposerAttention
    from control_affordance import field_function
    from abstract_understanding import AbstractUnderstanding,Relation,Proposal,Observation,Verification
    shell_var=bridge_type._situated_web_request.__globals__['_shell_browser_for_command']
    def row(ident,kind,box,**props):
        return {'id':ident,'kind':kind,'role':'textbox','label':'','placeholder':'','box':box,
                'point':[(box[0]+box[2])//2,(box[1]+box[3])//2],'multiline':kind!='text',**props}
    send={'role':'button','label':'Send'}
    search=row(1,'search',[20,30,300,70],role='searchbox',placeholder='Find records')
    a=row(2,'textarea',[60,450,740,550],placeholder='Leave a message',nearby_controls=[send])
    b=row(3,'editable',[400,110,780,180],nearby_controls=[{'role':'button','label':'Enviar'}],structure={'conversation_log':True})
    c=row(4,'text',[40,250,370,288],placeholder='Pergunte',nearby_controls=[{'role':'button','label':'Enviar'}])
    opaque=row(5,'editable',[70,480,730,550],nearby_controls=[{'role':'button','label':'↗'}])
    scenes=[
        ('novel_textarea',[search,a],2,'na caixa de mensagens escreva Mensagem de ensaio 731'),
        ('novel_unlabelled',[b,search],3,'clique na caixa de mensagens'),
        ('novel_single_line',[search,c],4,'clique no campo onde escrevo mensagens'),
        ('search_decoy',[search],None,'clique na barra de chat'),
        ('ambiguous',[a,b],None,'clique na barra de chat'),
        ('opaque',[opaque],None,'clique na barra de chat'),
    ]
    results=[]
    for name,fields,correct,request in scenes:
        cancel=Event()
        def check():
            require(not cancel.is_set() and time.monotonic()<budget.deadline_monotonic)
        budget=SimpleNamespace(check_active=check,deadline_monotonic=time.monotonic()+1.5,cancellation_event=cancel)
        bt=current_task_budget.set(budget)
        st=shell_var.set({'tab_id':TAB,'local_start':False})
        try:
            bbridge=FixtureBridge(bridge_type)
            host=FieldFixtureHost(name.replace('_','-'),fields,correct)
            bbridge._embedded_browser=host
            with authorization_scope(cancel):
                focus=bbridge._situated_web_request(request)
                receipt=focus.get('control_receipt',{})
                wrote=False
                if focus.get('status')=='EFFECT_VERIFIED':
                    result=focus if name=='novel_textarea' else bbridge._situated_web_request('escreva Mensagem de ensaio 731')
                    wrote=result.get('status')=='EFFECT_VERIFIED' and host.draft=='Mensagem de ensaio 731' and host.writes==1
                results.append({'case':name,'status':focus.get('status'),
                    'hypothesis':(receipt.get('functional_hypothesis') or {}).get('concept'),
                    'focus':receipt.get('editable_focus_verified') is True,'write':wrote,
                    'learned':receipt.get('schema_learned') is True,'clicks':host.clicks})
        except Exception as exc:
            results.append({'case':name,'status':'ERROR','error':type(exc).__name__})
        finally:
            cancel.set();shell_var.reset(st);current_task_budget.reset(bt)
    # Existing attention memory is tested separately in RAM, not on user data.
    # A synthetic focus receipt is deliberately supplied only to this isolated store.
    memory=ComposerAttention()
    old='https://first.example.org/';new='https://second.example.org/'
    stored=memory.learn('message composer',old,a,{'width':800,'height':600},
                         {'ok':True,'status':'OBSERVED','field_match':True,'focused':True})
    local_recall=bool(memory.recall('message composer',old))
    cross_recall=bool(memory.recall('message composer',new))
    before=field_function(opaque)
    after=field_function(opaque)
    relation=Relation('message_composer','has_function','compose_message','ui:function')
    proposal=Proposal(relation,Observation('structural','fixture:observation'))
    overlay=AbstractUnderstanding(lambda ident:[{'id':ident}],lambda p:Verification(
        p.relation.fingerprint,Observation('simulation','fixture:effect'),'SUPPORTED'))
    consolidation=overlay.learn(proposal)
    return {'cases':results,'memory':{'instance_schema_stored_in_ram':stored,'same_origin_recall':local_recall,
        'cross_origin_recall':cross_recall,'opaque_classification_changed':before!=after,
        'simulated_relation_consolidation':consolidation,'persistent_hmem_tested':False},
        'real_actions_executed':False,'function_of_message_delivery_verified':False}


def test_contextual_focus(bridge_type):
    """Same bridge routes as chat, synthetic host: late fields, stale refs, drafts."""
    from adaptive_resource_controller import current_task_budget
    from execution_authority import authorization_scope
    shell_var=bridge_type._situated_web_request.__globals__['_shell_browser_for_command']
    row={'id':2,'kind':'textarea','role':'textbox','label':'','placeholder':'Leave a message',
         'box':[60,450,740,550],'point':[400,500],'multiline':True,
         'nearby_controls':[{'role':'button','label':'Send'}]}
    other={'id':3,'kind':'search','role':'searchbox','label':'Search','placeholder':'Find',
           'box':[20,30,300,70],'point':[160,50],'multiline':False}
    class LateHost(FieldFixtureHost):
        def __init__(self):
            super().__init__('late-field',[other,row],2);self.probes=0
        def call(self,action,key=None,payload=None):
            result=super().call(action,key,payload)
            if action=='local_motor_poll' and self.pending=='field_probe':
                self.probes+=1
                if self.probes<4:result['fields']=[deepcopy(other)]
            return result
    for case in ('normal','changed_focus','changed_chat','expired','draft','late'):
        cancel=Event()
        budget=SimpleNamespace(check_active=lambda:require(not cancel.is_set()),
            deadline_monotonic=time.monotonic()+6,cancellation_event=cancel)
        bt=current_task_budget.set(budget)
        st=shell_var.set({'tab_id':TAB,'local_start':False})
        try:
            bridge=FixtureBridge(bridge_type)
            host=LateHost() if case=='late' else FieldFixtureHost('contextual-'+case,[other,row],2)
            bridge._embedded_browser=host
            with authorization_scope(cancel):
                if case=='late':
                    r=bridge._situated_web_request('no compositor de mensagem escreva oi.')
                    require(r['status']=='EFFECT_VERIFIED' and host.draft=='oi.' and host.probes>=4)
                    continue
                r=bridge._situated_web_request('clique na barra de chat')
                require(r['status']=='EFFECT_VERIFIED')
                if case=='changed_focus':host.focused=3
                if case=='changed_chat':bridge._active_workspace_chat='another-chat'
                if case=='expired':bridge._browser_editable_reference['expires']=0
                if case=='draft':host.draft='preserve me'
                r=bridge._situated_web_request('escreva oi.')
                if case=='normal':
                    require(r['status']=='EFFECT_VERIFIED' and host.draft=='oi.' and host.writes==1)
                    require(r['composition_receipt']['submit_requested'] is False)
                else:
                    require(r['status'] in ('TARGET_REQUIRED','TARGET_CHANGED') and host.writes==0)
                    if case=='draft':require(host.draft=='preserve me')
                require(bridge._browser_editable_reference is None)
        finally:
            cancel.set();shell_var.reset(st);current_task_budget.reset(bt)


def test_message_submission(bridge_type):
    from situated_web_intent import message_submission_intent
    from adaptive_resource_controller import current_task_budget
    from execution_authority import authorization_scope
    require(message_submission_intent('envie a mensagem')=='send')
    require(message_submission_intent('pressione enter')=='enter')
    require(message_submission_intent('não envie a mensagem') is None)
    require(message_submission_intent('como enviar a mensagem?') is None)
    shell_var=bridge_type._situated_web_request.__globals__['_shell_browser_for_command']
    row={'id':2,'kind':'textarea','role':'textbox','label':'','placeholder':'Leave a message',
         'box':[60,450,740,550],'point':[400,500],'multiline':True,
         'nearby_controls':[{'role':'button','label':'Send'}]}
    class SubmitHost(FieldFixtureHost):
        def __init__(self):
            super().__init__('submit-fixture',[row],2);self.focused=2;self.draft='oi.';self.submits=0
        def call(self,action,key=None,payload=None):
            if action=='local_motor_start' and payload['mode'] in ('field_submit','field_enter','field_submit_verify'):
                require(payload['expected_url']==self.context['url'] and payload['expected_generation']==self.context['generation'])
                self.pending=payload['mode'];self.args=payload
                return {'ok':True,'request_id':'submit'}
            if action=='local_motor_poll' and self.pending in ('field_submit','field_enter','field_submit_verify'):
                if self.pending=='field_submit_verify':
                    return {'ok':True,'status':'OBSERVED','field_match':True,'editor_cleared':not self.draft}
                if self.args['text']!=self.draft:return {'ok':True,'status':'OBSERVED','dispatch_confirmed':False,'reason':'DRAFT_CHANGED'}
                self.submits+=1;self.draft=''
                return {'ok':True,'status':'OBSERVED','dispatch_confirmed':True,'method':'FIXTURE'}
            return super().call(action,key,payload)
    for case in ('send','enter','changed','no_ref','wrong_chat'):
        cancel=Event();budget=SimpleNamespace(check_active=lambda:require(not cancel.is_set()),
            deadline_monotonic=time.monotonic()+3,cancellation_event=cancel)
        bt=current_task_budget.set(budget);st=shell_var.set({'tab_id':TAB,'local_start':False})
        try:
            bridge=FixtureBridge(bridge_type);host=SubmitHost();bridge._embedded_browser=host
            from situated_web_intent import situation
            ctx=situation({'tab_id':TAB,'local_start':False},host,False)
            if case!='no_ref':
                bridge._browser_draft_reference={'chat':bridge._active_workspace_chat if case!='wrong_chat' else 'other',
                    'context':ctx,'field':row,'text':'oi.','expires':time.monotonic()+90}
            if case=='changed':host.draft='changed'
            with authorization_scope(cancel):
                result=bridge._send_command_impl('pressione enter' if case=='enter' else 'envie a mensagem')
                if case in ('send','enter'):
                    require(result['status']=='EFFECT_VERIFIED' and host.submits==1)
                    require(result['submission_receipt']['delivery_verified'] is False)
                    bridge._send_command_impl('envie a mensagem')
                    require(host.submits==1)
                else:require(host.submits==0 and result['status'] in ('TARGET_REQUIRED','GOAL_UNVERIFIED'))
        finally:
            cancel.set();shell_var.reset(st);current_task_budget.reset(bt)


def test_dialogue_context(bridge_type):
    from browser_dialogue_context import dialogue_answer,dialogue_episode,read_dialogue_intent
    from adaptive_resource_controller import current_task_budget
    from situated_web_intent import situation
    before={'title':'Synthetic Service','rows':[{'actor':'unknown','text':'Welcome'},{'actor':'unknown','text':'Terms'}],'truncated':False}
    after={'title':'Synthetic Service','rows':[{'actor':'unknown','text':'Welcome'},{'actor':'user','text':'oi.'},
            {'actor':'assistant','text':'Hello, how can I help?'},{'actor':'unknown','text':'Terms'}],'truncated':False}
    class DialogueHost(FixtureHost):
        def call(self,action,key=None,payload=None):
            if action=='local_motor_start' and payload['mode']=='dialogue_probe':
                require(payload['expected_url']==self.context['url'] and payload['expected_generation']==self.context['generation'])
                return {'ok':True,'request_id':'dialogue'}
            if action=='local_motor_poll' and payload['request_id']=='dialogue':
                return {'ok':True,'status':'OBSERVED',**deepcopy(after)}
            return super().call(action,key,payload)
    bridge=FixtureBridge(bridge_type);host=DialogueHost();host.context['url']=TARGET;bridge._embedded_browser=host
    shell={'tab_id':TAB,'local_start':False}
    ctx=situation(shell,host,False)
    episode=dialogue_episode(ctx,bridge._active_workspace_chat,{'text':'oi.'},before,{'submission_receipt':{'dispatch_confirmed':True}})
    require(episode is not None and 'Welcome' not in str(episode['before']))
    bridge._browser_dialogue_episode=episode
    cancel=Event();budget=SimpleNamespace(check_active=lambda:require(not cancel.is_set()),
        deadline_monotonic=time.monotonic()+4,cancellation_event=cancel)
    shell_var=bridge_type._situated_web_request.__globals__['_shell_browser_for_command']
    bt=current_task_budget.set(budget);st=shell_var.set(shell)
    try:
        for question in ('qual foi a resposta?','qual foi a resposta do service?','o que ele respondeu?'):
            r=bridge._send_command_impl(question)
            require(r['status']=='OBSERVED' and 'Hello, how can I help?' in r['reply'] and 'Terms' not in r['reply'])
            require(r['dialogue_receipt']['model_calls']==0)
        r=bridge._send_command_impl('qual foi a resposta do other?')
        require(r['status']=='TARGET_REQUIRED')
        r=bridge._send_command_impl('com quem estamos falando?')
        require('service.example.org' in r['reply'] and 'modelo local' in r['reply'])
        after['rows']=[{'actor':'unknown','text':'Welcome'},{'actor':'assistant','text':'Old reply'}]
        require(bridge._send_command_impl('qual foi a resposta?')['status']=='PERCEPTION_INCOMPLETE')
        after['rows']=[{'actor':'unknown','text':'oi.'},{'actor':'unknown','text':'New candidate'},{'actor':'unknown','text':'Terms'}]
        r=bridge._send_command_impl('qual foi a resposta?')
        require('New candidate' in r['reply'] and 'autoria não confirmada' in r['reply'] and 'Terms' not in r['reply'])
        host.context['generation']+=1
        require(bridge._send_command_impl('qual foi a resposta?')['status']=='PERCEPTION_INCOMPLETE')
    finally:
        cancel.set();shell_var.reset(st);current_task_budget.reset(bt)


def test_pragmatic_plan_contract():
    import json
    from browser_task_plan import parse_plan,candidate_request,resume_request
    from situated_web_intent import internal_browser_sequence,message_submission_intent
    from internal_browser import natural_internal_navigation
    from browser_dialogue_context import dialogue_answer,episode_context_matches,dialogue_episode
    req='mim querer Atlas na tela mensagem oi respota ler e continuar conversa'
    steps=[{'op':'open_service','value':'Atlas'},{'op':'write','value':'oi'},{'op':'send'},{'op':'read_reply'}]
    require(candidate_request(req) and parse_plan(json.dumps({'steps':steps}),req)==steps)
    require(candidate_request('no compositor de mensagem escreva oi.'))
    require(candidate_request('qual foi a resposta?'))
    require(not candidate_request('/inference status'))
    require(parse_plan(json.dumps({'steps':[{'op':'open_service','value':'invented'},{'op':'write','value':'oi'}]}),req) is None)
    require(parse_plan(json.dumps({'steps':[{'op':'open_service','value':'Atlas'},{'op':'send'}]}),req) is None)
    require(resume_request('continue o plano'))
    require(internal_browser_sequence('abra o navegador pesquise Atlas e clique no primeiro link')['ordinal']['rank']==1)
    require(natural_internal_navigation('abra o navegador no Atlas')=='/navegador abrir Atlas')
    require(message_submission_intent('nvie a mensagem.')=='send')
    before={'title':'Atlas','rows':[],'truncated':False}
    after={'title':'Atlas','rows':[{'actor':'user','text':'oi'},{'actor':'assistant','text':'Olá'}],'truncated':False}
    ctx={**CONTEXT,'url':TARGET}
    ep=dialogue_episode(ctx,'chat',{'text':'oi'},before,{'submission_receipt':{'dispatch_confirmed':True}})
    nextctx={**ctx,'url':TARGET+'conversation/1','generation':2}
    require(episode_context_matches(ep,nextctx,'chat',after))
    require(not episode_context_matches(ep,{**nextctx,'url':SOURCE},'chat',after))
    require(dialogue_answer({'kind':'reply','name':''},ctx,after,None)[0]=='OBSERVED')


def test_deliberation_contract():
    import json
    from browser_task_plan import candidate_request,parse_decision,goal_frames,service_matches,grounded_fast_path
    request='manda oi pro Atlas'
    steps=[{'op':'write','value':'oi'},{'op':'send'}]
    raw=json.dumps({'route':'web','recipient':'Atlas','steps':steps})
    require(candidate_request(request) and not grounded_fast_path(request))
    d=parse_decision(raw,request);require(d is not None and d['steps']==steps)
    frames=goal_frames(steps,'Atlas');require(frames[0].arguments()['value']=='oi' and frames[1].postconditions==('dispatch_observed',))
    require(parse_decision(raw,'não '+request) is None)
    require(parse_decision(raw,request+'?') is None)
    require(parse_decision(raw.replace('oi','inventado'),request) is None)
    ctx={**CONTEXT,'url':'https://atlas.example.org/'}
    require(service_matches(ctx,'Atlas') and not service_matches(ctx,'Gemini'))
    require(parse_decision(json.dumps({'route':'web','recipient':'Atlas','steps':[{'op':'open_service','value':'Atlas'}]}),'abra Atlas') is not None)


def test_typed_queue():
    from browser_task_plan import propose,resume
    from execution_authority import authorization_scope
    import json
    ctx={**CONTEXT,'url':'https://atlas.example.org/'}
    steps=[{'op':'write','value':'oi'},{'op':'send'}]
    class Bridge:
        _active_workspace_chat='synthetic'
        _embedded_browser=None
        def __init__(self):self.calls=[];self.fail=False
        def _budgeted_conversation(self,prompt,**kw):return SimpleNamespace(text=json.dumps({'route':'web','recipient':'Atlas','steps':steps}),finish_reason='stop')
        def _situated_web_request(self,text,*,typed):
            require(text=='' and typed['expected_context']==ctx)
            self.calls.append(typed['op'])
            if typed['op']=='write':return {'status':'TARGET_REQUIRED' if self.fail else 'EFFECT_VERIFIED','reply':'fixture'}
            require(typed['op']=='send')
            return {'status':'GOAL_UNVERIFIED','reply':'fixture dispatch','submission_receipt':{'dispatch_confirmed':True,'delivery_verified':False}}
    cancel=Event();budget=SimpleNamespace(check_active=lambda:require(not cancel.is_set()),deadline_monotonic=time.monotonic()+2,cancellation_event=cancel)
    for fail in (False,True):
        b=Bridge();b.fail=fail
        require(propose(b,'manda oi pro Atlas',budget,ctx)['status']=='PLAN_PROPOSED' and not b.calls)
        with authorization_scope(cancel):r=resume(b,ctx,budget)
        require(b.calls==(['write'] if fail else ['write','send']))
        require(r['status']==('PARTIAL' if fail else 'PLAN_COMPLETED'))
        require(b._browser_task_plan is None)
    b=Bridge();propose(b,'manda oi pro Atlas',budget,ctx)
    with authorization_scope(cancel):r=resume(b,{**ctx,'generation':2},budget)
    require(r['status']=='TARGET_CHANGED' and not b.calls)


def test_cog01_visual_source():
    from cognitive_artifact_intent import artifact_intent, observed_visual_source
    for text in ('faça uma representação visual do que está no navegador',
                 'crie um diagrama do conteúdo atual do navegador',
                 'mostre um esquema visual da estrutura da página'):
        require(observed_visual_source(text)=='browser')
        require(artifact_intent(text).kind=='observed_visual')
    for text in ('desenhe um círculo no navegador',
                 'não faça uma representação visual do que está no navegador',
                 'faça uma representação visual do que está no navegador e envie a mensagem'):
        require(observed_visual_source(text) is None)


def test_cog01_long_source():
    from cognitive_long_reading import passages, read_message
    import json
    source=''.join('linha %04d: %s\n' % (i,'á'*20+'x'*31) for i in range(480))
    require(''.join(p.text for p in passages(source))==source)
    def infer(stage,prompt,schema,model):
        if stage=='cog01_synthesis':
            return SimpleNamespace(text='Síntese sintética [E1].',finish_reason='stop',model='fixture')
        body=json.loads(prompt.split('\n',1)[1])['passage']
        i=body.index('linha')
        return SimpleNamespace(text=json.dumps({'items':[{'kind':'evidence','quote':body[i:i+11],'note':'observação'}]}),finish_reason='stop',model='fixture')
    result=read_message(source,infer,lambda:None)
    require(result['status']=='CONVERSATION' and result['dispatched'] is False)
    require(result['cog01']['semantic_coverage']=='UNVERIFIED')
    require(len(result['cog01']['records'])==len(passages(source)))
    for record in result['cog01']['records']:
        require(source[record['start']:record['end']]==record['quote'])


def test_cog02_working_context():
    import hashlib
    from cognitive_context import CognitiveContext, conversational_working_context
    m=CognitiveContext(None)
    text='Contexto anterior. '+('informação intermediária '*120)+'Objetivo: verificar referências. Restrição: não alterar arquivos.'
    source={'role':'user','id':'source-one','text':text}
    quote='não alterar arquivos'
    start=text.index(quote)
    result={'status':'CONVERSATION','cog01':{'source_sha256':hashlib.sha256(text.encode('utf-8')).hexdigest(),
        'records':[{'kind':'constraint','start':start,'end':start+len(quote),'quote':quote},
                   {'kind':'objective','start':0,'end':4,'quote':'inventado'}]}}
    require(m.remember_cognitive_turn('chat-one','task-one',source,result))
    require(not m.remember_cognitive_turn('chat-two','task-two',source,result))
    require(not m.remember_cognitive_turn('chat-one','task-one',source,result))
    short={'role':'user','id':'source-two','text':'Certo.'}
    require(m.remember_cognitive_turn('chat-one','task-two',short,{'status':'CONVERSATION'}))
    history=[source,short]
    found=m.working_context('chat-one',history,'qual era a restrição?')
    require(len(found['turns'])==2 and len(found['evidence'])==1)
    require(found['evidence'][0]['quote']==quote and found['evidence'][0]['start']==start)
    require(found['action_authorized'] is False and found['facts_verified'] is False)
    require(not m.working_context('chat-two',history,'restrição')['turns'])
    require(not m.working_context('chat-one',[{**source,'text':text+' editado'}],'restrição')['turns'])
    bridge=SimpleNamespace(_cognitive_context=m,_active_workspace_chat='chat-one',_chat_history=history)
    require(conversational_working_context(bridge,'restrição',archive_reader=lambda scope:[])['evidence'][0]['quote']==quote)
    for i in range(48):
        row={'role':'user','id':'new-'+str(i),'text':'Nova mensagem'}
        history.append(row)
        require(m.remember_cognitive_turn('chat-one','new-'+str(i),row,{'status':'CONVERSATION'}))
    stats=m.working_stats('chat-one')
    require(stats=={'turns':12,'anchored_turns':1,'evictions':38,'anchor_evictions':0})
    recalled=m.working_context('chat-one',history,'restrição')
    require(recalled['evidence'][0]['quote']==quote)
    require(recalled['objective_candidates'][0]['status']=='HISTORICAL_UNCONFIRMED')
    require(not m.working_context('chat-one',history[1:],'restrição')['evidence'])
    # A changed source cannot confer knowledge or resurrect authority.
    require(not m.working_context('chat-one',[{**source,'text':text+' editado'},*history[1:]],'restrição')['evidence'])
    return {'routine_turns':48,'retained_anchor':True,'retained_turns':stats['turns'],
            'evictions':stats['evictions'],'anchor_evictions':stats['anchor_evictions'],
            'facts_verified':False,'transfer_tested':False}


def test_cog02_durable_context():
    import hashlib
    from cognitive_context import CognitiveContext
    from workspace_chat_archive import _merge_working_anchors, _anchor_metadata
    quote='não alterar arquivos'
    text='informação anterior '*200+quote
    digest=hashlib.sha256(text.encode('utf-8')).hexdigest()
    pending={'source_id':'kernel-id','source_sha256':digest,
             'anchors':[{'start':len(text)-len(quote),'end':len(text),'kind':'constraint'}]}
    source={'role':'user','id':'gui-id','text':text}
    rows=[dict(source)]
    require(_merge_working_anchors(rows,[],[pending])==['kernel-id'])
    metadata=rows[0]['workingAnchor']
    # Recreated context; the source is no longer in the 120-message history.
    m=CognitiveContext(None)
    recalled=m.working_context('chat-one',[],'qual era a restrição?',archived=[(rows[0],metadata)])
    require(recalled['evidence'][0]['quote']==quote)
    require(recalled['action_authorized'] is False)
    unchanged=[dict(source)]
    _merge_working_anchors(unchanged,rows,[])
    require(unchanged[0]['workingAnchor']==metadata)
    edited=[{**source,'text':text+' editado'}]
    _merge_working_anchors(edited,rows,[])
    require('workingAnchor' not in edited[0])
    require(_anchor_metadata(edited[0]['text'],metadata) is None)
    ambiguous=[dict(source),{**source,'id':'second'}]
    require(not _merge_working_anchors(ambiguous,[],[pending]))
    require(not any('workingAnchor' in row for row in ambiguous))
    require(not m.working_context('chat-two',[],'restrição')['evidence'])


def test_ac01_concept_acquisition():
    import json
    from concept_acquisition import units,source_material
    text='Nera é uma linguagem experimental. Luma utiliza Nera.'
    rows=[{'subject':'Nera','predicate':'is_a','object':'linguagem experimental',
           'evidence':'Nera é uma linguagem experimental.','negative':False,
           'number':'singular','conditions':[],'context':''},
          {'subject':'Luma','predicate':'uses','object':'Nera',
           'evidence':'Luma utiliza Nera.','negative':False,
           'number':'singular','conditions':[],'context':''},
          {'subject':'Nera','predicate':'causes','object':'Zota',
           'evidence':'Nera causa Zota.','negative':False,
           'number':'singular','conditions':[],'context':''}]
    found,state=units(text,'fixture',lambda prompt:json.dumps({'relations':rows}))
    require(state=='PROPOSED')
    require({r['roles']['predicate'] for r in found}=={'is_a','uses'})
    require(all(text[r['start']:r['end']] in (rows[0]['evidence'],rows[1]['evidence']) for r in found))
    require(source_material(text,{'status':'CONVERSATION','dispatched':False,'supplied_material':True})==(('user_material',text),))
    require(not source_material(text,{'status':'CONVERSATION','dispatched':False,'reply':text}))


def test_ac02_planned_research():
    from test_cognitive_research import (test_contextual_identity_research_and_audit,
                                         test_unrelated_results_do_not_become_identity)
    test_contextual_identity_research_and_audit()
    test_unrelated_results_do_not_become_identity()


def test_ac02b_identity():
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from test_concept_identity import (test_persistent_spelling_and_qualified_title,
        test_ambiguity_and_redirect,test_incomplete_index_refuses_nomination)
    with TemporaryDirectory(prefix='brainnet-ac02b-') as directory:
        test_persistent_spelling_and_qualified_title(Path(directory))
    with TemporaryDirectory(prefix='brainnet-ac02b-') as directory:
        test_ambiguity_and_redirect(Path(directory))
    test_incomplete_index_refuses_nomination()


def test_oc01_cognitive_trace():
    from test_cognitive_trace import test_task_isolation_and_bounded_trace,test_inference_purpose_is_explicit_not_generated
    test_task_isolation_and_bounded_trace()
    test_inference_purpose_is_explicit_not_generated()


def test_ac03_integrated_association():
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from test_concept_association import test_mixed_association_and_trace,test_truncated_neighborhood_not_used
    with TemporaryDirectory(prefix='brainnet-ac03-') as directory:
        test_mixed_association_and_trace(Path(directory))
    test_truncated_neighborhood_not_used()


def test_d2_neural_relation():
    from test_d2_neural_relation import (test_replanning_uses_actual_failed_lookup,
        test_two_definitions_do_not_establish_a_relation,
        test_private_and_unrelated_targets_are_rejected,
        test_model_can_request_clarification_without_lookup,test_cancel_before_lookup)
    test_replanning_uses_actual_failed_lookup()
    test_two_definitions_do_not_establish_a_relation()
    test_private_and_unrelated_targets_are_rejected()
    test_model_can_request_clarification_without_lookup()
    test_cancel_before_lookup()
