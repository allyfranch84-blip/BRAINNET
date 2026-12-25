"""Validate the exact translator and consumer contracts, not model accuracy."""
import json
from types import SimpleNamespace
from threading import Event
import pytest
import intent_translation as intent
import browser_task_plan as planner
import cognitive_context
import execution_authority


class Budget:
    def __init__(self):
        self.cancellation_event=Event()
    def check_active(self):
        if self.cancellation_event.is_set():raise RuntimeError('cancelled')


class Bridge:
    def __init__(self,raw,finish='stop'):
        self.raw=raw
        self.finish=finish
        self._active_workspace_chat='test-chat'
        self._browser_task_plan=None
        self.calls=[]
    def _budgeted_conversation(self,prompt,**kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=self.raw,finish_reason=self.finish,
                               model='local-fixture',output_tokens=21)


@pytest.fixture(autouse=True)
def fixture_context(monkeypatch):
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{})


def encoded(effect,kind,target=''):
    return json.dumps({'effect':effect,'kind':kind,'target':target},ensure_ascii=False)


@pytest.mark.parametrize('text,target,original',[
    ('coloque o gemini','Gemini','gemini'),
    ('ponha o Gemini em vista','gemini','Gemini'),
    ('bote o YouTube na tela','youtube','YouTube'),
    ('deixe o observatório disponível','observatório','observatório'),
    ('fale com o Gemini','Gemini','Gemini'),
])
def test_literal_grounding_is_case_insensitive(text,target,original):
    b=Bridge(encoded('access','digital',target))
    r=planner.deliberate(b,text,Budget())
    assert r['status']=='PLAN_PROPOSED' and not r['dispatched']
    assert b._browser_task_plan['steps']==[{'op':'open_service','value':original}]
    assert b.calls[0]['intent_schema']==intent.schema()
    assert r['intent_translation']['model']=='local-fixture'
    assert len(b.calls)==1


@pytest.mark.parametrize('raw,code',[
    ('','EMPTY_OUTPUT'),
    ('not json','INVALID_JSON'),
    ('{"effect":"access","effect":"answer","kind":"digital","target":"gemini"}','INVALID_JSON'),
    ('{}','INVALID_FIELDS'),
    (encoded('launch','digital','gemini'),'INVALID_EFFECT'),
    (encoded('access','none','gemini'),'MISSING_ENTITY_KIND'),
    (encoded('access','digital','google'),'TARGET_NOT_LITERAL'),
    (encoded('access','digital','mini'),'TARGET_NOT_LITERAL'),
    (encoded('access','digital'),'MISSING_TARGET'),
    (encoded('no_action','digital','gemini'),'INCONSISTENT_EMPTY_GOAL'),
])
def test_exact_diagnostic(raw,code):
    decision,reason=intent.parse(raw,'coloque o gemini')
    assert decision is None and reason==code


def test_invalid_output_never_recreates_literal_fallback():
    b=Bridge('not json')
    r=planner.deliberate(b,'abra a mente',Budget())
    assert r['status']=='CLARIFICATION_REQUIRED'
    assert r['intent_translation']['code']=='INVALID_JSON'
    assert 'local-fixture' in r['reply']
    assert b._browser_task_plan is None


def test_abstract_goal_routes_only_to_answer():
    b=Bridge(encoded('answer','abstract'))
    result=planner.deliberate(b,'abra a mente',Budget(),answer=lambda:{'status':'CONVERSATION','reply':'Metáfora','dispatched':False})
    assert result['status']=='CONVERSATION'
    assert b._browser_task_plan is None


def test_unknown_kind_is_not_a_search_plan():
    b=Bridge(encoded('access','unknown','Aurora'))
    r=planner.deliberate(b,'quero acessar Aurora',Budget())
    assert r['status']=='CLARIFICATION_REQUIRED'
    assert b._browser_task_plan is None


def test_diagnostic_only_does_not_create_plan():
    b=Bridge(encoded('access','digital','gemini'))
    r=planner.deliberate(b,'coloque o gemini',Budget(),diagnostic_only=True)
    assert r['status']=='OBSERVED'
    assert r['semantic_proposal']['effect']=='access'
    assert b._browser_task_plan is None


def test_truncated_output_is_not_used():
    b=Bridge(encoded('access','digital','gemini'),'length')
    r=planner.deliberate(b,'coloque o gemini',Budget())
    assert r['intent_translation']['code']=='TRUNCATED_OUTPUT'
    assert b._browser_task_plan is None


def test_no_action_never_dispatches():
    b=Bridge(encoded('no_action','none'))
    r=planner.deliberate(b,'não abra o gemini',Budget())
    assert r['status']=='CONVERSATION' and b._browser_task_plan is None


def test_local_registered_app_is_delegated():
    b=Bridge(encoded('access','digital','paint'))
    assert planner.deliberate(b,'ponha o paint em vista',Budget()) is None
    assert b._browser_task_plan is None


def test_cancellation_stops_translation():
    b=Bridge(encoded('access','digital','gemini'))
    budget=Budget()
    budget.cancellation_event.set()
    with pytest.raises(RuntimeError):planner.deliberate(b,'abre o gemini',budget)
    assert b.calls==[] and b._browser_task_plan is None


def test_known_destination_reuses_direct_url_after_confirmation(monkeypatch):
    b=Bridge(encoded('access','digital','YouTube'))
    calls=[]
    def navigate(url,**kwargs):
        calls.append(url)
        return {'status':'TAB_REQUESTED','reply':'requested','dispatched':False}
    b._contextual_site_navigation=navigate
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda *a:None)
    assert planner.deliberate(b,'bote o YouTube na tela',Budget())['status']=='PLAN_PROPOSED'
    assert calls==[]
    r=planner.resume(b,None,Budget())
    assert calls==['https://www.youtube.com/']
    assert r['task_plan']['phase']=='DIRECT_NAVIGATION_REQUESTED'
    assert b._browser_task_plan is None


def test_no_fallback_without_semantic_evidence():
    b=Bridge('not json')
    assert planner.propose_named_discovery(b,'abra a mente',Budget(),None,reason='INVALID') is None
    assert b._browser_task_plan is None


def test_invalid_observation_reconsiders_read_only_without_vocabulary_gate():
    b=Bridge(encoded('observe','abstract'))
    outputs=iter([encoded('observe','abstract'),encoded('answer','abstract')])
    def infer(prompt,**kwargs):
        b.calls.append(prompt)
        return SimpleNamespace(text=next(outputs),finish_reason='stop',model='local',output_tokens=10)
    b._budgeted_conversation=infer
    r=planner.deliberate(b,'saudações amistosas',Budget(),answer=lambda:{'status':'CONVERSATION','reply':'Resposta','dispatched':False})
    assert r['status']=='CONVERSATION' and not r['dispatched']
    assert len(b.calls)==2 and 'exclusivamente informativa' in b.calls[1]
    assert r['intent_translation']['first_pass']['code']=='INVALID_OBSERVATION_GOAL'
    assert b._browser_task_plan is None

def test_specialist_receives_same_validated_goal_once():
    b=Bridge(encoded('specialist','none'))
    calls=[]
    def execute(goal):
        calls.append(goal)
        return {'status':'TARGET_REQUIRED','reply':'inspect target','dispatched':False}
    r=planner.deliberate(b,'localize o controle de ampliação',Budget(),specialist=execute)
    assert calls==[{'effect':'specialist','kind':'none','target':''}]
    assert r['intent_translation']['effect']=='specialist' and not r['dispatched']
    assert len(b.calls)==1

def test_diagnostic_does_not_call_specialist():
    b=Bridge(encoded('specialist','none'))
    def forbidden(goal):raise AssertionError('diagnostic must not dispatch')
    assert planner.deliberate(b,'localize o controle',Budget(),specialist=forbidden,diagnostic_only=True)['status']=='OBSERVED'

def test_negation_does_not_call_specialist():
    b=Bridge(encoded('no_action','none'))
    def forbidden(goal):raise AssertionError('negative intent')
    assert planner.deliberate(b,'não clique',Budget(),specialist=forbidden)['status']=='CONVERSATION'

def test_explanation_binds_literal_concept_without_motor():
    b=Bridge(encoded('explain','abstract','dobradiça'))
    calls=[]
    r=planner.deliberate(b,'me conte o significado de dobradiça',Budget(),
        concept_answer=lambda goal:(calls.append(goal) or {'status':'CONVERSATION','reply':'from memory','dispatched':False}))
    assert calls[0]['target']=='dobradiça' and r['intent_translation']['concept_target']=='dobradiça'
    assert not r['dispatched'] and b._browser_task_plan is None
    assert intent.parse(encoded('explain','digital','dobradiça'),'dobradiça')[0] is None
    assert intent.parse(encoded('explain','abstract','inventado'),'dobradiça')[0] is None


def test_genesis_temporal_intent_consumes_reader_not_answer_or_action():
    b=Bridge(encoded('observe_change','digital'))
    calls=[]
    b._read_genesis_changes=lambda:(calls.append('genesis') or {'status':'OBSERVED_SAMPLE','reply':'sample differences','dispatched':False})
    result=planner.deliberate(b,'o que mudou na tela?',Budget())
    assert calls==['genesis'] and result['status']=='OBSERVED_SAMPLE'
    assert not result['dispatched'] and b._browser_task_plan is None
    result=planner.deliberate(b,'o que mudou na página?',Budget(),{'kind':'NATIVE_TAB'})
    assert calls==['genesis'] and result['status']=='PERCEPTION_INCOMPLETE'
    assert intent.parse(encoded('observe_change','abstract'),'o que mudou?')[0] is None



def test_intent_uses_shared_working_memory_without_second_lookup(monkeypatch):
    historical={'turns':[{'source_id':'a','user_excerpt':'restrição anterior'}],
                'evidence':[{'source_id':'a','quote':'não alterar o original'}],
                'facts_verified':False,'action_authorized':False}
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{
        'working_memory':historical})
    def forbidden(*a,**k):raise AssertionError('duplicate archive lookup')
    monkeypatch.setattr(cognitive_context,'conversational_working_context',forbidden)
    b=Bridge(encoded('answer','abstract'))
    prompts=[]
    def infer(prompt,**kwargs):
        prompts.append(prompt)
        return SimpleNamespace(text=b.raw,finish_reason='stop',model='local',output_tokens=10)
    b._budgeted_conversation=infer
    goal,receipt=intent.translate(b,'qual a restrição?',Budget())
    assert goal['effect']=='answer' and receipt['working_memory_sources']==1
    assert 'não alterar o original' in prompts[0]


def test_scope_change_during_intent_rejects_proposal_and_reconsideration():
    b=Bridge(encoded('access','digital','gemini'))
    def infer(prompt,**kwargs):
        b.calls.append(prompt)
        b._active_workspace_chat='other'
        return SimpleNamespace(text=b.raw,finish_reason='stop',model='local',output_tokens=10)
    b._budgeted_conversation=infer
    r=planner.deliberate(b,'coloque o gemini',Budget(),{'kind':'NATIVE_TAB'})
    assert r['code']=='DELIBERATION_SCOPE_CHANGED'
    assert len(b.calls)==1 and b._browser_task_plan is None and not r['dispatched']


def test_scope_change_during_web_plan_discards_steps():
    b=Bridge(json.dumps({'route':'web','recipient':'','steps':[{'op':'search','value':'neuronios'}]}))
    def infer(prompt,**kwargs):
        b._active_workspace_chat='other'
        return SimpleNamespace(text=b.raw,finish_reason='stop',model='local',output_tokens=10)
    b._budgeted_conversation=infer
    r=planner.propose(b,'pesquise neuronios',Budget())
    assert r['code']=='DELIBERATION_SCOPE_CHANGED'
    assert b._browser_task_plan is None and not r['dispatched']



def test_intent_receives_goal_continuity_but_cannot_reuse_historical_target(monkeypatch):
    continuity={'workspace_goal':{'operation':'search','status':'PENDING','missing':['scope'],
        'requires_revalidation':True,'action_authorized':False}}
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{
        'goal_continuity':continuity})
    b=Bridge(encoded('search','digital','consulta anterior'))
    def infer(prompt,**kwargs):
        assert 'goal_continuity' in prompt and '"missing": ["scope"]' in prompt
        return SimpleNamespace(text=b.raw,finish_reason='stop',model='local',output_tokens=10)
    b._budgeted_conversation=infer
    result=planner.deliberate(b,'e agora?',Budget())
    assert result['code']=='TARGET_NOT_LITERAL'
    assert b._browser_task_plan is None and not result['dispatched']



def test_intent_consumes_shared_capability_inventory_once(monkeypatch):
    import operational_self
    state={'capabilities':{'desktop_control_focus':{'status':'REGISTERED_PRECONDITION_MISSING'}},
           'action_authorized':False,'effect_verified':False}
    monkeypatch.setattr(cognitive_context,'deliberation_context',lambda *a,**k:{'operational_self':state})
    monkeypatch.setattr(operational_self,'operational_state',lambda *a,**k:pytest.fail('duplicate inventory'))
    b=Bridge(encoded('answer','abstract'))
    def infer(prompt,**kwargs):
        assert 'REGISTERED_PRECONDITION_MISSING' in prompt
        return SimpleNamespace(text=b.raw,finish_reason='stop',model='local',output_tokens=10)
    b._budgeted_conversation=infer
    goal,receipt=intent.translate(b,'o que falta?',Budget())
    assert goal['effect']=='answer' and receipt['context']=='AVAILABLE'


@pytest.mark.parametrize('utterance,target,number',[
    ('descreva o que está no monitor 1?','monitor 1',1),
    ('Me relate a cena que aparece no segundo monitor','segundo monitor',2),
    ('Que conteúdo você consegue distinguir visualmente na tela?','tela',None),
    ('Conte o que está exposto no display número 2','display número 2',2),
])
def test_semantic_sensor_consumer_does_not_require_sentence_pattern(utterance,target,number):
    from visual_attention import screen_scene_request
    assert screen_scene_request(utterance) is None
    b=Bridge(encoded('observe_screen','digital',target))
    calls=[]
    b._read_semantic_screen_scene=lambda scope,budget:(
        calls.append(scope) or {'status':'VISUAL_HYPOTHESIS','reply':'fixture','dispatched':False})
    result=planner.deliberate(b,utterance,Budget(),{'kind':'NATIVE_TAB'},
        answer=lambda:pytest.fail('no generic answer'),specialist=lambda _:pytest.fail('no action'))
    assert result['status']=='VISUAL_HYPOTHESIS' and not result['dispatched']
    assert calls==[{'number':number}] and len(b.calls)==1
    assert b.calls[0]['vehicle_stage']=='intent_route'
    assert result['intent_translation']['effect']=='observe_screen'

@pytest.mark.parametrize('utterance,target',[
    ('descreva o monitor 1','monitor 2'),
    ('descreva o monitor 1','monitor'),
    ('descreva o primeiro monitor','monitor'),
    ('descreva o monitor 1 e monitor 2','monitor 1'),
    ('descreva o monitor 1 e 2','monitor 1'),
    ('não descreva o monitor 1','monitor 1'),
    ('descreva o monitor 0','monitor 0'),
    ('descreva o monitor principal','monitor'),
    ('descreva o monitor 123','monitor 123'),
    ('descreva a janela ativa','janela ativa'),
])
def test_semantic_sensor_rejects_invented_or_ambiguous_scope(utterance,target):
    result,code=intent.parse(encoded('observe_screen','digital',target),utterance)
    assert result is None and code=='INVALID_SCREEN_SCOPE'

def test_invalid_provider_recovers_read_only_once():
    import time
    from inference_backend import InvalidResponse
    b=Bridge('')
    calls=[]
    def infer(prompt,**kwargs):
        calls.append(kwargs)
        if len(calls)==1:raise InvalidResponse('fixture')
        return SimpleNamespace(text=encoded('observe_screen','digital','monitor 1'),
            finish_reason='stop',model='local-fixture',output_tokens=10)
    b._budgeted_conversation=infer
    b._read_semantic_screen_scene=lambda scope,budget:{'status':'VISUAL_HYPOTHESIS','dispatched':False,'scope':scope}
    budget=Budget();budget.deadline_monotonic=time.monotonic()+90
    r=planner.deliberate(b,'descreva o que está no monitor 1?',budget)
    assert r['status']=='VISUAL_HYPOTHESIS' and r['scope']=={'number':1}
    assert len(calls)==2 and calls[1]['vehicle_stage']=='intent_recovery'
    assert r['intent_translation']['first_pass']['code']=='INFERENCE_INVALIDRESPONSE'

def test_failed_translation_recovery_cannot_dispatch_action():
    import time
    b=Bridge('')
    calls=[]
    def infer(prompt,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(text='not json' if len(calls)==1 else encoded('specialist','none'),
            model='local-fixture',finish_reason='stop',output_tokens=10)
    b._budgeted_conversation=infer
    budget=Budget();budget.deadline_monotonic=time.monotonic()+90
    r=planner.deliberate(b,'uma tarefa nova',budget,
        specialist=lambda _:pytest.fail('no action after invalid proposal'))
    assert r['status']=='CLARIFICATION_REQUIRED' and not r['dispatched']
    assert r['intent_translation']['code']=='READ_ONLY_EFFECT_REJECTED' and len(calls)==2

def test_diagnostic_does_not_capture_semantically_selected_screen():
    b=Bridge(encoded('observe_screen','digital','monitor 1'))
    b._read_semantic_screen_scene=lambda *_:pytest.fail('diagnostic cannot capture')
    assert planner.deliberate(b,'descreva o que está no monitor 1?',Budget(),
        diagnostic_only=True)['semantic_proposal']['effect']=='observe_screen'

def test_bridge_semantic_consumer_calls_existing_visual_observer(monkeypatch):
    import ast
    from pathlib import Path
    import visual_attention
    import perception_route
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_read_semantic_screen_scene')
    ns={};exec(compile(ast.Module(body=[fn],type_ignores=[]),'BRAINNET.py','exec'),ns)
    observed=[]
    monkeypatch.setattr(visual_attention,'observe_screen_scene',lambda kernel,scope,report:(
        observed.append((kernel,scope)) or {'status':'VISUAL_HYPOTHESIS','dispatched':False}))
    kernel=object();b=SimpleNamespace(_kernel=kernel)
    r=ns['_read_semantic_screen_scene'](b,{'number':1},Budget())
    assert r['status']=='VISUAL_HYPOTHESIS' and observed==[(kernel,{'number':1})]


@pytest.mark.parametrize('effect,kind,target',[
    ('observe','digital','monitor 1'),('observe','physical','monitor 1'),
    ('observe','physical',''),('observe','digital',''),
    ('observe','digital','monitor'),('observe_screen','physical','monitor 1'),
])
def test_observation_contract_accepts_grounded_physical_and_digital(effect,kind,target):
    b=Bridge(encoded(effect,kind,target))
    calls=[]
    b._read_semantic_screen_scene=lambda scope,budget:(
        calls.append(scope) or {'status':'VISUAL_HYPOTHESIS','dispatched':False})
    r=planner.deliberate(b,'descreva o que está no monitor 1',Budget())
    assert r['status']=='VISUAL_HYPOTHESIS'
    assert calls==[{'number':1}] and len(b.calls)==1
    assert r['intent_translation']['effect']=='observe_screen'
    assert r['intent_translation']['proposal_effect']==effect
    assert r['intent_translation']['proposal_kind']==kind

@pytest.mark.parametrize('text,kind,target',[
    ('descreva o monitor 1','digital','monitor 2'),
    ('descreva o monitor 1 e monitor 2','digital',''),
    ('descreva o monitor 1 ou 2','physical','monitor'),
    ('não descreva o monitor 1','physical','monitor 1'),
    ('descreva o monitor principal','digital',''),
    ('descreva o monitor 123','digital',''),
    ('descreva o monitor 1','abstract','monitor 1'),
])
def test_observe_alias_rejects_ambiguous_or_unsafe_sensor(text,kind,target):
    goal,code=intent.parse(encoded('observe',kind,target),text)
    assert goal is None and code=='INVALID_OBSERVATION_GOAL'

def test_browser_observation_unmodified_without_screen_entity():
    goal,code=intent.parse(encoded('observe','digital'),'qual conteúdo está nessa página?')
    assert code=='TRANSLATED' and goal=={'effect':'observe','kind':'digital','target':''}

def test_bad_observation_recovery_changes_transport_stage_once():
    import time
    b=Bridge('')
    calls=[]
    def infer(prompt,**kwargs):
        calls.append(kwargs)
        raw=encoded('observe','abstract','monitor 1') if len(calls)==1 else encoded('observe','physical','monitor 1')
        return SimpleNamespace(text=raw,finish_reason='stop',model='brainnet-qwen3:0.6b-q8',output_tokens=21)
    b._budgeted_conversation=infer
    b._read_semantic_screen_scene=lambda scope,budget:{'status':'VISUAL_HYPOTHESIS','dispatched':False,'scope':scope}
    budget=Budget();budget.deadline_monotonic=time.monotonic()+90
    r=planner.deliberate(b,'descreva o que está no monitor 1',budget)
    assert r['status']=='VISUAL_HYPOTHESIS' and r['scope']=={'number':1}
    assert len(calls)==2 and calls[1]['vehicle_stage']=='intent_recovery'
    assert calls[1]['intent_retry_from']=='brainnet-qwen3:0.6b-q8'
    assert r['intent_translation']['first_pass']['code']=='INVALID_OBSERVATION_GOAL'

def test_embedding_prototypes_rank_by_cosine_and_reject_bad_vectors():
    vectors=[(1.,0.)]+[(.9,.1) if label=='observe_screen' else (0.,1.) for label,_ in intent.INTENT_PROFILES]
    rank=intent.ranked_intent_candidates(vectors)
    assert rank[0]['effect']=='observe_screen' and rank[0]['cosine']>.99 and len(rank)==3
    vectors[0]=(0.,0.)
    assert intent.ranked_intent_candidates(vectors)==[]

def test_encoder_catalog_priority_and_pressure():
    entries=[{'name':'all-minilm:latest','digest':'a','size':50*1024**2},
        {'name':'qwen3-embedding:0.6b-q8','digest':'q','size':650*1024**2}]
    assert intent.choose_route_encoder(entries,6*1024**3)==('qwen3-embedding:0.6b-q8','q')
    assert intent.choose_route_encoder(entries,4*1024**3)==('all-minilm:latest','a')
    assert intent.choose_route_encoder(entries,2*1024**3) is None
    assert intent.choose_route_encoder([entries[0],entries[0]],6*1024**3) is None
    assert intent.choose_route_encoder([dict(entries[1],remote_host='remote')],6*1024**3) is None

def test_embedding_shortlist_is_consumed_but_cannot_override_model_decision():
    b=Bridge(encoded('answer','abstract'))
    b._intent_embedding_candidates=lambda text,budget:{'status':'RANKED','model':'qwen3-embedding:0.6b-q8',
        'candidates':[{'effect':'observe_screen','cosine':.95}]}
    def infer(prompt,**kwargs):
        assert '"semantic_candidates"' in prompt and '"cosine": 0.95' in prompt
        return SimpleNamespace(text=b.raw,finish_reason='stop',model='local',output_tokens=10)
    b._budgeted_conversation=infer
    b._read_semantic_screen_scene=lambda *_:pytest.fail('similarity cannot capture')
    r=planner.deliberate(b,'Explique o funcionamento de um monitor',Budget(),answer=lambda:{'status':'CONVERSATION','dispatched':False})
    assert r['status']=='CONVERSATION'
    assert r['intent_translation']['embedding_model']=='qwen3-embedding:0.6b-q8'

def test_missing_encoder_does_not_block_model():
    b=Bridge(encoded('observe','physical','monitor 1'))
    b._intent_embedding_candidates=lambda text,budget:{'status':'UNAVAILABLE_OR_PRESSURE'}
    b._read_semantic_screen_scene=lambda scope,budget:{'status':'VISUAL_HYPOTHESIS','dispatched':False,'scope':scope}
    r=planner.deliberate(b,'descreva o que está no monitor 1',Budget())
    assert r['status']=='VISUAL_HYPOTHESIS' and r['intent_translation']['embedding_status']=='UNAVAILABLE_OR_PRESSURE'


def test_bridge_embedding_uses_installed_encoder_on_cpu_and_caches_only_capabilities(monkeypatch):
    import ast,time
    from pathlib import Path
    import psutil,inference_backend
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_intent_embedding_candidates')
    ns={'time':time,'json':json,'OLLAMA_GENERATE_URL':'http://127.0.0.1:11435/api/generate'}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'BRAINNET.py','exec'),ns)
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def read(self,*args):
            return json.dumps({'models':[{'name':'qwen3-embedding:0.6b-q8','digest':'local','size':600*1024**2}]}).encode()
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:lambda *a,**k:Response())
    monkeypatch.setattr(psutil,'virtual_memory',lambda:SimpleNamespace(available=6*1024**3))
    requests=[]
    def embed(req):
        requests.append(req)
        return SimpleNamespace(vectors=tuple((1.,0.) for _ in req.inputs),input_tokens=10)
    monkeypatch.setattr(inference_backend,'supervised_conversation_backend',lambda *a:SimpleNamespace(embed=embed))
    bridge=SimpleNamespace(_kernel=SimpleNamespace(),_push_event=lambda *a:None)
    budget=SharedTaskBudget('test','FAST',time.monotonic()+90,Event(),ExecutionLimits(8,8,3,4096))
    a=ns['_intent_embedding_candidates'](bridge,'mensagem privada de teste',budget)
    b=ns['_intent_embedding_candidates'](bridge,'outra mensagem',budget)
    assert a['status']==b['status']=='RANKED'
    assert requests[0].cpu_only is True and requests[0].model=='qwen3-embedding:0.6b-q8'
    assert len(requests[0].inputs)==len(intent.INTENT_PROFILES)+1 and requests[1].inputs==('outra mensagem',)
    assert len(bridge._intent_profile_vectors[1])==len(intent.INTENT_PROFILES)
    assert 'mensagem privada' not in repr(bridge._intent_profile_vectors)
    assert budget.snapshot()['inference_calls_used']==2 and budget.snapshot()['inflight']==0


def test_web_plan_cannot_discard_grounded_monitor_scope():
    import time
    b=Bridge(encoded('web_plan','none'))
    calls=[]
    def infer(prompt,**kwargs):
        calls.append(kwargs)
        if len(calls)>2:pytest.fail('no web planner after sensor conflict')
        raw=b.raw if len(calls)==1 else encoded('observe','physical','monitor 1')
        return SimpleNamespace(text=raw,finish_reason='stop',model='local',output_tokens=10)
    b._budgeted_conversation=infer
    b._read_semantic_screen_scene=lambda scope,budget:{'status':'VISUAL_HYPOTHESIS','dispatched':False,'scope':scope}
    budget=Budget();budget.deadline_monotonic=time.monotonic()+90
    r=planner.deliberate(b,'descreva o que está no monitor 1',budget)
    assert r['status']=='VISUAL_HYPOTHESIS' and r['scope']=={'number':1}
    assert len(calls)==2 and calls[1]['vehicle_stage']=='intent_recovery'
    assert r['intent_translation']['scope_conflict']=='SCREEN_VS_WEB_PLAN'


def test_web_plan_monitor_conflict_never_executes_if_reconsideration_fails():
    import time
    b=Bridge(encoded('web_plan','none'))
    budget=Budget();budget.deadline_monotonic=time.monotonic()+90
    r=planner.deliberate(b,'descreva o que está no monitor 1',budget)
    assert r['status']=='CLARIFICATION_REQUIRED' and not r['dispatched'] and len(b.calls)==2
    assert r['intent_translation']['code']=='READ_ONLY_EFFECT_REJECTED'


def named_link_fixture():
    from unittest.mock import Mock
    ctx={'kind':'NATIVE_TAB','status':'LOADED','tab_id':'t','generation':3,'url':'https://www.google.com/search?q=ma%C3%A7%C3%A3'}
    row={'url':'https://pt.wikipedia.org/wiki/Ma%C3%A7%C3%A3','label':'Maçã – Wikipédia, a enciclopédia livre',
         'box':[10,30,400,60],'point':[200,45],'same_tab':True,'sponsored':False,'structural_role':'heading_link'}
    probe={'ok':True,'status':'OBSERVED','links':[row],'scroll':[0,0],'can_scroll_down':True}
    return ctx,row,probe,Mock(return_value=probe)


def test_named_source_resolves_literal_entity_with_real_observed_href():
    from browser_link_grounding import resolve_named_link
    from situated_web_intent import explicit_click_reference
    ctx,row,probe,op=named_link_fixture()
    literal=explicit_click_reference('clique no link da wikipédia~')
    assert literal=='link da wikipédia~'
    result=resolve_named_link(object(),ctx,literal,operation=op)
    assert result['status']=='OBSERVED' and result['target']['href']==row['url']
    assert result['reference_mode']=='OBSERVED_SOURCE_DOMAIN'
    assert op.call_count==2 and all(c.kwargs['data']=={'results_only':True} for c in op.call_args_list)
    assert not result['action_authorized']


def test_named_source_refuses_spoof_subdomain_and_ambiguous_or_sponsored():
    from browser_link_grounding import resolve_named_link
    ctx,row,probe,op=named_link_fixture()
    op.return_value={**probe,'links':[{**row,'url':'https://wikipedia.evil.org/wiki/Ma%C3%A7%C3%A3'}]}
    r=resolve_named_link(object(),ctx,'link da Wikipédia',operation=op)
    assert r['status']=='NOT_OBSERVED' and 'target' not in r
    op.return_value={**probe,'links':[row,{**row,'url':'https://en.wikipedia.org/wiki/Apple','box':[10,80,400,110]}]}
    assert resolve_named_link(object(),ctx,'link da Wikipédia',operation=op)['status']=='AMBIGUOUS'
    op.return_value={**probe,'links':[{**row,'sponsored':True}]}
    r=resolve_named_link(object(),ctx,'link da Wikipédia',operation=op)
    assert r['status']=='TARGET_REQUIRED' and r['link_rejection']=='sponsored'
    assert 'target' not in r


def test_named_source_revalidates_same_href_and_scroll():
    from browser_link_grounding import resolve_named_link
    ctx,row,probe,op=named_link_fixture()
    op.return_value=None
    op.side_effect=[probe,{**probe,'links':[{**row,'url':'https://pt.wikipedia.org/wiki/Outra'}]}]
    assert resolve_named_link(object(),ctx,'link da Wikipédia',operation=op)['status']=='TARGET_CHANGED'


def test_named_link_semantic_proposal_cannot_invent_url_or_act_on_question():
    from situated_web_intent import parse_intent,situated_intent_schema,effect_evidence
    raw=json.dumps({'action':'follow_named_link','target':'resultado da Wikipédia','domain':'','engine':'','rank':''})
    text='abra o resultado da Wikipédia'
    assert parse_intent(raw,text)['action']=='follow_named_link'
    assert effect_evidence(text,'follow_named_link')
    assert parse_intent(raw,'abra o resultado de outro site') is None
    assert parse_intent(raw,'qual o resultado da Wikipédia?')['action']!='follow_named_link'
    assert not effect_evidence('não abra o resultado da Wikipédia','follow_named_link')
    assert 'follow_named_link' in situated_intent_schema()['properties']['action']['enum']


def test_exact_named_link_bridge_bypasses_semantic_transport(monkeypatch):
    import ast
    from pathlib import Path
    from contextvars import ContextVar
    from unittest.mock import Mock
    import situated_web_intent,browser_local_motor,browser_link_grounding
    from adaptive_resource_controller import current_task_budget
    ctx,row,probe,op=named_link_fixture()
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8'))
    fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_situated_web_request')
    ns={'_shell_browser_for_command':ContextVar('test_shell',default=None)}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'BRAINNET.py','exec'),ns)
    monkeypatch.setattr(situated_web_intent,'situation',lambda *_:ctx)
    monkeypatch.setattr(browser_local_motor,'run_local_operation',Mock(side_effect=AssertionError('no field probe for source')))
    original_resolve=browser_link_grounding.resolve_named_link
    monkeypatch.setattr(browser_link_grounding,'resolve_named_link',lambda host,context,label,budget:
        original_resolve(host,context,label,budget=budget,operation=op))
    clicked=Mock(return_value={'status':'BROWSER_REQUESTED','dispatched':False})
    monkeypatch.setattr(browser_link_grounding,'click_observed_link',clicked)
    bridge=SimpleNamespace(_embedded_browser=object(),_active_workspace_chat='chat',_budgeted_conversation=Mock(side_effect=AssertionError('no model')))
    token=current_task_budget.set(Budget())
    try:r=ns['_situated_web_request'](bridge,'clique no link da wikipédia~')
    finally:current_task_budget.reset(token)
    assert r['status']=='BROWSER_REQUESTED' and r['situated_intent']['source']=='OBSERVED_SOURCE_DOMAIN'
    assert clicked.call_args.args[2]['href']==row['url']
    bridge._budgeted_conversation.assert_not_called()


def capability(cap,target=''):
    return json.dumps({'capability':cap,'target':target},ensure_ascii=False)


def test_semantic_capability_schema_removes_redundant_type():
    assert set(intent.schema()['required'])=={'capability','target'}
    assert 'follow_visible_link' in intent.schema()['properties']['capability']['enum']
    assert 'follow_visible_link' not in intent.schema(read_only=True)['properties']['capability']['enum']
    goal,code=intent.parse(capability('observe_screen'),'descreva o que está no monitor 1?')
    assert code=='TRANSLATED' and goal=={'effect':'observe_screen','kind':'digital','target':'monitor 1'}


@pytest.mark.parametrize('utterance',[
    'clique no primeiro link a','novamente clique no primeiro link',
    'clique no primeiro link novamente','por favor clique no primeiro link',
])
def test_semantic_link_capability_consumes_literal_rank_without_web_planner(utterance):
    b=Bridge(capability('follow_visible_link'))
    ctx={'kind':'NATIVE_TAB','status':'LOADED','generation':3,'tab_id':'t','url':'https://www.google.com/search?q=ma%C3%A7%C3%A3'}
    seen=[]
    b._situated_web_request=lambda text,typed:(seen.append(typed) or {'status':'BROWSER_REQUESTED','dispatched':False})
    r=planner.deliberate(b,utterance,Budget(),ctx)
    assert r['status']=='BROWSER_REQUESTED' and len(b.calls)==1
    assert seen==[{'op':'follow_result','value':1,'results_only':False,'rank_scope':'all','expected_context':ctx}]


@pytest.mark.parametrize('text',[
    'não clique no primeiro link','qual é o primeiro link?',
    'clique no primeiro link e pesquise outra coisa',
    'clique no primeiro link ou no segundo link',
])
def test_semantic_link_capability_does_not_authorize_negation_question_or_compound(text):
    b=Bridge(capability('follow_visible_link'))
    b._situated_web_request=lambda *a,**k:pytest.fail('no ambiguous click')
    ctx={'kind':'NATIVE_TAB','status':'LOADED','generation':3,'tab_id':'t','url':'https://www.google.com'}
    r=planner.deliberate(b,text,Budget(),ctx)
    assert not r['dispatched'] and r['status'] in ('CLARIFICATION_REQUIRED','TARGET_REQUIRED')


def test_semantic_screen_conflict_recovery_with_two_field_contract():
    import time
    b=Bridge('')
    calls=[]
    def infer(prompt,**kwargs):
        calls.append(kwargs)
        raw=capability('web_plan') if len(calls)==1 else capability('observe_screen','monitor 1')
        return SimpleNamespace(text=raw,model='local',finish_reason='stop',output_tokens=9)
    b._budgeted_conversation=infer
    b._read_semantic_screen_scene=lambda scope,budget:{'status':'VISUAL_HYPOTHESIS','scope':scope,'dispatched':False}
    budget=Budget();budget.deadline_monotonic=time.monotonic()+90
    r=planner.deliberate(b,'descreva o que está no monitor 1?',budget)
    assert r['status']=='VISUAL_HYPOTHESIS' and r['scope']=={'number':1}
    assert calls[1]['vehicle_stage']=='intent_recovery' and calls[1]['intent_schema']==intent.schema(read_only=True)


def test_navigation_keeps_click_receipt_not_success_and_rejects_wrong_scope():
    from browser_pointer_gesture import navigation_dispatch_receipt,read_navigation_dispatch_receipt
    job=SimpleNamespace(mode='pointer_event',expected_link='https://pt.wikipedia.org/wiki/Apple',
                        dispatched=2,url='https://www.google.com/search?q=apple',generation=3)
    record=navigation_dispatch_receipt({'id':'id','job':job},clock=lambda:0.)
    args={'request_id':'id','expected_url':job.url,'expected_generation':3}
    result=read_navigation_dispatch_receipt(record,args,clock=lambda:2.)
    assert result=={'ok':False,'status':'NAVIGATION_AFTER_DISPATCH','events_dispatched':2,'trajectory':[]}
    assert read_navigation_dispatch_receipt(record,{**args,'expected_generation':4},clock=lambda:2.) is None
    assert read_navigation_dispatch_receipt(record,{**args,'request_id':'other'},clock=lambda:2.) is None
    assert read_navigation_dispatch_receipt(record,args,clock=lambda:11.) is None
    job.dispatched=1
    assert navigation_dispatch_receipt({'id':'id','job':job}) is None


def test_system_surface_semantic_capability_consumes_native_method_not_web():
    from unittest.mock import Mock
    text='clique no botão para abrir o menu iniciar'
    b=Bridge(json.dumps({'capability':'open_start_menu','target':'menu iniciar'}))
    b._open_native_start_menu=Mock(return_value={'status':'EFFECT_VERIFIED','dispatched':True,'reply':'fixture'})
    budget=Budget()
    result=planner.deliberate(b,text,budget)
    assert result['status']=='EFFECT_VERIFIED'
    b._open_native_start_menu.assert_called_once_with(budget,activation='invoke')
    assert b._browser_task_plan is None
    b._open_native_start_menu.reset_mock()
    assert planner.deliberate(b,text,budget,diagnostic_only=True)['status']=='OBSERVED'
    b._open_native_start_menu.assert_not_called()


@pytest.mark.parametrize('text',['não clique no menu iniciar','como abrir o menu iniciar?','abra o menu iniciar e pesquise Paint'])
def test_system_surface_semantic_proposal_never_grants_extra_authority(text):
    decision,reason=intent.parse(json.dumps({'capability':'open_start_menu','target':'menu iniciar'}),text)
    assert decision is None and reason=='INVALID_SYSTEM_SURFACE_GOAL'


def test_failed_operational_translation_does_not_escalate_to_chat_quality():
    import time
    b=Bridge('');calls=[]
    def infer(prompt,**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(text='not json' if len(calls)==1 else encoded('answer','abstract','menu iniciar e clique em configurações'),model='local-fixture',finish_reason='stop',output_tokens=10)
    b._budgeted_conversation=infer
    budget=Budget();budget.deadline_monotonic=time.monotonic()+180
    r=planner.deliberate(b,'abra o menu iniciar e clique em configurações',budget,answer=lambda:pytest.fail('must not escalate to prose'))
    assert r['code']=='OPERATIONAL_RECONSIDERATION_UNRESOLVED' and not r['dispatched'] and len(calls)==2

def test_native_system_sequence_is_typed_and_consumed_once():
    from unittest.mock import Mock
    b=Bridge(json.dumps({'capability':'native_system_sequence','target':''}))
    b._run_system_sequence=Mock(return_value={'status':'PARTIAL','dispatched':True,'reply':'fixture'})
    r=planner.deliberate(b,'abra o menu iniciar e clique em configurações',Budget())
    assert r['status']=='PARTIAL' and b._run_system_sequence.call_count==1
