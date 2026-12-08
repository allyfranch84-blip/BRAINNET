import numpy as np
from PIL import Image
import pytest
from model_role import role,generation_blocked,catalog_roles
from conversation_policy import choose_model
from visual_feature_scan import scan_frame
from visual_representation import validate_visual,parse_visual
from operational_self import report

def test_embedding_role_not_generation():
    assert role('all-minilm:latest')=='EMBEDDING_ONLY'
    assert role('nomic-embed-text:latest')=='EMBEDDING_ONLY'
    assert role('alias:latest',{'details':{'family':'bert'}})=='EMBEDDING_ONLY'
    assert role('alias:latest',{'capabilities':['embedding']})=='EMBEDDING_ONLY'
    assert role('alias:latest',{'capabilities':['completion','vision']})=='VISION_TEXT'
    assert generation_blocked('all-minilm:latest')
    assert choose_model(['all-minilm:latest'],'FAST','all-minilm:latest') is None
    assert choose_model(['all-minilm:latest','qwen2.5:0.5b'],'FAST','all-minilm:latest')=='qwen2.5:0.5b'

def test_catalog_unknown_is_not_verified():
    assert catalog_roles([{'name':'alias'},{'name':'qwen2.5:7b'}])=={'alias':'UNKNOWN','qwen2.5:7b':'TEXT_GENERATION'}

def test_identity_invalid_encoder_config():
    from test_kernel_k04e_self_model import bridge
    r=report(bridge(),{'model':'all-minilm:latest','automatic':False})
    assert 'indevidamente' in r['reply'] and r['operational_self']['model_role']=='EMBEDDING_ONLY'

def test_flat_frame_has_no_edges_or_non_dc_energy():
    s=scan_frame(Image.new('RGB',(1920,1080),(32,64,128)),1)
    assert s['summary']['edge_regions']==0 and s['summary']['radial_power']==[0,0,0]
    assert s['summary']['model_calls']==0
    assert s['visual']['color']=='204080'*(48*27)
    assert s['visual']['cols']==48 and s['visual']['rows']==27
    assert validate_visual(s['visual'])==s['visual']

def test_frequency_distinguishes_smooth_and_stripes():
    x=np.arange(384)
    def signal(k):
        v=np.rint(128+100*np.sin(2*np.pi*k*x/384)).astype(np.uint8)
        a=np.tile(v,(216,1))
        return scan_frame(Image.fromarray(a).convert('RGB'),2)['summary']
    low=signal(2);high=signal(21)
    assert low['radial_power'][0]>.8 and high['radial_power'][2]>.8
    assert high['edge_density']>low['edge_density']
    assert not high['semantic_verified'] and not high['action_authorized']

def test_nontext_geometry_and_filters():
    a=np.zeros((216,384,3),np.uint8)
    a[50:170,100:300]=[192,48,96]
    r=scan_frame(Image.fromarray(a),1)
    assert r['summary']['regions'] and r['summary']['edge_density']>0
    assert len(r['visual']['spectrum'])==1152
    assert r['visual']['contrast']!=r['visual']['edges']
    assert r['summary']['regions'][0]['kind']=='edge_region'

def test_validation_rejects_invalid_geometry_and_channels():
    v=scan_frame(Image.new('RGB',(30,20)),1)['visual']
    for invalid in ({**v,'cols':49},{**v,'color':'a'},{**v,'spectrum':'x'*1152}):
        with pytest.raises(ValueError):validate_visual(invalid)
    import json
    with pytest.raises(ValueError):parse_visual('/visual json '+json.dumps(v))

def test_ocr_semantic_prompt_receives_pixel_features():
    from browser_context_read import interpretation_prompt
    info=scan_frame(Image.new('RGB',(60,40)),1)['summary']
    p=interpretation_prompt('O que está na tela?',{'source':'OCR_MONITOR','blocks':[{'id':'1','text':'texto','rect':[0,0,10,10]}],'visual_features':info})
    assert 'pixel_features' in p and 'frequências' in p and 'não identidade' in p


def test_encoder_identity_does_not_claim_llm():
    from conversation_router import local_conversation
    r=local_conversation('Quem é você?',model_settings={'model':'all-minilm:latest'})
    assert 'não é gerador de texto' in r['reply'] and 'all-minilm' in r['reply']

def test_feature_only_capture_does_not_need_ocr():
    from test_kernel_k04c_screen_evidence import vision,run
    from unittest.mock import Mock
    v=vision()
    cb=Mock(return_value=True)
    r=run(v,on_frame=cb,frame_only=True)
    assert r['status']=='FRAME_OBSERVED' and r['ocr_calls']==0
    v.capture_screen_region.assert_called_once()
    v.extrair_texto_e_coordenadas.assert_not_called()

def test_failed_feature_only_falls_back_to_existing_ocr():
    from test_kernel_k04c_screen_evidence import vision,run
    v=vision()
    r=run(v,on_frame=lambda frame:False,frame_only=True)
    assert r['status']=='OBSERVED_SAMPLE' and r['ocr_calls']>0

def test_feature_only_context_change_discard():
    from test_kernel_k04c_screen_evidence import vision,run
    v=vision()
    checks=iter([True,True,False])
    r=run(v,on_frame=lambda frame:True,frame_only=True,revalidate=lambda:next(checks))
    assert r['status']=='TARGET_CHANGED'
    v.extrair_texto_e_coordenadas.assert_not_called()

def test_manual_selection_rejects_encoder_without_writing(monkeypatch):
    import ast
    import re
    import json
    import urllib.request
    from pathlib import Path
    from unittest.mock import Mock
    from types import SimpleNamespace as NS
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_manual_capability_command')
    response=Mock()
    response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False)
    response.read.return_value=json.dumps({'models':[{'name':'all-minilm:latest'},{'name':'alias:latest','details':{'family':'bert'}}]}).encode()
    save=Mock(side_effect=AssertionError('no config write'))
    import inference_backend
    opener=Mock(return_value=response)
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:opener)
    scope={'re':re,'json':json,'urllib':NS(request=NS(urlopen=Mock(side_effect=AssertionError('default transport')))),
           'OLLAMA_GENERATE_URL':'http://127.0.0.1:11435/api/generate','_save_app_config':save}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'kernel_selector','exec'),scope)
    for name in ('all-minilm:latest','alias:latest'):
        command='/modelo usar '+name
        result=scope[fn.name](NS(),command,command)
        assert result['status']=='MODEL_ROLE_MISMATCH'
    save.assert_not_called()
    assert opener.call_count==2
    assert all(c.args==('http://127.0.0.1:11435/api/tags',) and c.kwargs=={'timeout':3} for c in opener.call_args_list)
    scope['urllib'].request.urlopen.assert_not_called()

def test_kernel_draw_consumes_pixel_map_before_model(monkeypatch):
    from test_kernel_k04d_functional_scene import bridge_method
    from unittest.mock import Mock
    from types import SimpleNamespace as NS
    v=scan_frame(Image.new('RGB',(80,40),'red'),1)
    b=NS(_kernel=NS(),_read_visible_content=Mock(return_value={'status':'FRAME_OBSERVED','reply':'frame fixture',
            'visual_map':v['visual'],'visual_features':v['summary'],'visual_sample':{'status':'FRAME_OBSERVED'}}))
    out=bridge_method(monkeypatch,'_draw_situated_browser')(b,'monitor:1')
    assert out['visual']==v['visual'] and out['visual_representation_kind']=='PIXEL_FEATURE_MAP'
    assert out['observation_receipt']['model_calls']==0 and not out['goal_verified']
    assert b._read_visible_content.call_args.kwargs['include_visual_map'] is True


@pytest.mark.parametrize('name', ['all-minilm:latest','intfloat/multilingual-e5-small',
                                  'multilingual-e5-base:latest','multilingual-e5-large',
                                  'INTFLOAT/multilingual-e5-large-instruct:latest'])
def test_c3_known_encoders_rejected_by_model_selection_and_backend(name):
    from inference_backend import HTTPInferenceBackend, InferenceRequest, ConfigurationError
    from unittest.mock import Mock
    assert role(name)=='EMBEDDING_ONLY'
    assert generation_blocked(name)
    assert choose_model([name],'FAST',name) is None
    for kind, endpoint in [('ollama','http://127.0.0.1:11435'),('llamacpp','http://127.0.0.1:8080')]:
        opener=Mock(side_effect=AssertionError('encoder must not reach generation HTTP'))
        backend=HTTPInferenceBackend(endpoint,name,kind,opener=opener)
        req=InferenceRequest(prompt='fixture',messages=[{'role':'user','content':'fixture'}],request_id='c3-role')
        for call in (backend.generate,backend.chat,lambda r:list(backend.stream(r)),
                     lambda r:list(backend.stream_events(r,chat=True))):
            with pytest.raises(ConfigurationError,match='embeddings') as error:
                call(req)
            assert error.value.request_id=='c3-role'
            assert not backend.cancel('c3-role')
        opener.assert_not_called()


def test_c3_ollama_request_override_cannot_select_encoder():
    from inference_backend import HTTPInferenceBackend, InferenceRequest, ConfigurationError
    from unittest.mock import Mock
    opener=Mock(side_effect=AssertionError('no inference'))
    backend=HTTPInferenceBackend('http://127.0.0.1:11435','qwen2.5:1.5b','ollama',opener=opener)
    with pytest.raises(ConfigurationError,match='embeddings'):
        backend.generate(InferenceRequest(prompt='fixture',model='intfloat/multilingual-e5-small'))
    opener.assert_not_called()


def test_c3_unknown_alias_and_text_model_keep_existing_generation_contract():
    import json
    from inference_backend import HTTPInferenceBackend, InferenceRequest
    from unittest.mock import MagicMock, Mock
    for model in ('alias:latest','qwen2.5:1.5b'):
        response=MagicMock()
        response.__enter__.return_value=response
        response.read.return_value=json.dumps({'response':'fixture','done':True,'done_reason':'stop'}).encode()
        opener=Mock(return_value=response)
        backend=HTTPInferenceBackend('http://127.0.0.1:11435',model,'ollama',opener=opener)
        assert backend.generate(InferenceRequest(prompt='fixture')).text=='fixture'
        opener.assert_called_once()


@pytest.mark.parametrize('models,configured,expected', [
    ([], 'qwen2.5:7b', None),
    (['all-minilm:latest'], 'qwen2.5:7b', None),
    (['alias:latest'], 'uninstalled', None),
    (['alias:latest'], 'alias:latest', 'alias:latest'),
    (['alias:latest'], 'alias', 'alias:latest'),
    (['qwen2.5:0.5b'], 'qwen2.5:7b', 'qwen2.5:0.5b'),
    (['qwen2.5:1.5b'], 'intfloat/multilingual-e5-small', 'qwen2.5:1.5b'),
])
def test_c3_automatic_selection_returns_only_available_model(models,configured,expected):
    assert choose_model(models,'FAST',configured)==expected


@pytest.mark.parametrize('name',['all-minilm:latest','intfloat/multilingual-e5-small'])
def test_c3_supervisor_refuses_encoder_before_start_or_warmup(name):
    from inference_supervisor import InferenceSupervisor
    from unittest.mock import Mock
    supervisor=InferenceSupervisor()
    supervisor.model=name
    supervisor.kind='ollama'
    supervisor._spawn=Mock(side_effect=AssertionError('no spawn'))
    supervisor._stop_owned=Mock(side_effect=AssertionError('no stop'))
    supervisor._json=Mock(side_effect=AssertionError('no network'))
    assert supervisor.start() is False
    assert supervisor.state=='UNAVAILABLE'
    for method in (supervisor._attach_ollama,supervisor._warmup):
        with pytest.raises(RuntimeError,match='embedding-only'):
            method()
    supervisor._spawn.assert_not_called()
    supervisor._stop_owned.assert_not_called()
    supervisor._json.assert_not_called()


def test_c3_supervisor_probe_encoder_reports_blocked_without_generation():
    from inference_supervisor import InferenceSupervisor
    from unittest.mock import Mock
    supervisor=InferenceSupervisor()
    supervisor.model='all-minilm:latest'
    supervisor.kind='ollama'
    supervisor._json=Mock(side_effect=[{'version':'fixture'},{'models':[{'name':supervisor.model}]},{'models':[]}])
    out=supervisor.preflight(probe=True)
    assert out['selected_installed'] is True
    assert out['inference']=='BLOCKED_MODEL_ROLE'
    assert [c.args[0] for c in supervisor._json.call_args_list]==['/api/version','/api/tags','/api/ps']


@pytest.mark.parametrize('counts,expected', [
    ({'prompt_eval_count':128,'eval_count':7},(128,7)),
    ({'prompt_eval_count':0,'eval_count':0},(0,0)),
    ({'prompt_eval_count':True,'eval_count':-1},(None,None)),
    ({'prompt_eval_count':3.5,'eval_count':'7'},(None,None)),
    ({},(None,None)),
])
def test_c3_stream_terminal_receipt_preserves_only_reported_token_counts(counts,expected):
    import io,json
    from unittest.mock import Mock
    from inference_backend import HTTPInferenceBackend, InferenceRequest
    packet={'response':'fixture','done':True,'done_reason':'stop',**counts}
    opener=Mock(return_value=io.BytesIO((json.dumps(packet)+'\n').encode()))
    backend=HTTPInferenceBackend('http://127.0.0.1:11435','qwen2.5:1.5b','ollama',opener=opener)
    rows=list(backend.stream_events(InferenceRequest(prompt='fixture',request_id='c3-counts')))
    assert rows[0]=={'channel':'CONTENT','text':'fixture'}
    assert rows[1]['state']=='COMPLETED'
    assert (rows[1]['input_tokens'],rows[1]['output_tokens'])==expected
    assert not backend.cancel('c3-counts')


def test_c3_stream_cancellation_after_last_content_never_confirms_completion():
    import io,json,threading
    from unittest.mock import Mock
    from inference_backend import HTTPInferenceBackend, InferenceRequest, InferenceCancelled
    event=threading.Event()
    packet={'response':'fixture','done':True,'done_reason':'stop','prompt_eval_count':12,'eval_count':1}
    opener=Mock(return_value=io.BytesIO((json.dumps(packet)+'\n').encode()))
    backend=HTTPInferenceBackend('http://127.0.0.1:11435','qwen2.5:1.5b','ollama',opener=opener)
    stream=backend.stream_events(InferenceRequest(prompt='fixture',request_id='c3-final',cancellation_event=event))
    assert next(stream)=={'channel':'CONTENT','text':'fixture'}
    event.set()
    with pytest.raises(InferenceCancelled):next(stream)
    assert not backend.cancel('c3-final')


@pytest.mark.parametrize('metadata,expected', [
    ({'details':{'family':'bert'}},'EMBEDDING_ONLY'),
    ({'capabilities':['embedding']},'EMBEDDING_ONLY'),
    ({'capabilities':['tools']},'NO_COMPLETION'),
])
def test_c3_supervisor_uses_catalog_role_for_renamed_encoder(metadata,expected):
    from inference_supervisor import InferenceSupervisor
    from unittest.mock import Mock
    supervisor=InferenceSupervisor()
    supervisor.model='renamed'
    supervisor.kind='ollama'
    row={'name':'renamed:latest',**metadata}
    version={'version':'fixture'}
    catalog={'models':[row]}
    supervisor._json=Mock(side_effect=[version,catalog,{'models':[]}])
    receipt=supervisor.preflight(probe=True)
    assert receipt['selected_installed'] is True
    assert receipt['selected_role']==expected
    assert receipt['inference']=='BLOCKED_MODEL_ROLE'
    assert [c.args[0] for c in supervisor._json.call_args_list]==['/api/version','/api/tags','/api/ps']
    supervisor._json=Mock(side_effect=[version,catalog])
    with pytest.raises(RuntimeError,match='no text generation'):
        supervisor._attach_ollama()
    supervisor._alive=Mock(return_value=True)
    supervisor._json=Mock(side_effect=[version,catalog])
    with pytest.raises(RuntimeError,match='no text generation'):
        supervisor._warmup()
    assert [c.args[0] for c in supervisor._json.call_args_list]==['/api/version','/api/tags']


def test_c3_supervisor_preserves_existing_text_alias_attach():
    from inference_supervisor import InferenceSupervisor
    from unittest.mock import Mock
    supervisor=InferenceSupervisor()
    supervisor.model='renamed'
    supervisor.kind='ollama'
    supervisor._json=Mock(side_effect=[{'version':'fixture'},
        {'models':[{'name':'renamed:latest','capabilities':['completion']}]}])
    supervisor._attach_ollama()
    assert supervisor.state=='AVAILABLE'
    assert supervisor._json.call_count==2


def test_c3_supervisor_rejects_duplicate_catalog_identity():
    from inference_supervisor import InferenceSupervisor
    from unittest.mock import Mock
    supervisor=InferenceSupervisor()
    supervisor.model='renamed'
    supervisor.kind='ollama'
    supervisor._json=Mock(side_effect=[{'version':'fixture'},
        {'models':[{'name':'renamed','capabilities':['embedding']},
                   {'name':'renamed','capabilities':['completion']}]}])
    with pytest.raises(ValueError,match='ambíguo'):
        supervisor._attach_ollama()


def test_c3_catalog_malformed_family_is_not_generation_evidence():
    assert role('alias',{'details':{'family':['bert']}})=='UNKNOWN'


@pytest.mark.parametrize("reverse",[False,True])
def test_c3_catalog_duplicate_identity_never_overwrites_capability(reverse):
    rows=[{'name':'alias:latest','capabilities':['embedding']},
          {'name':'alias:latest','capabilities':['completion']},
          {'name':'qwen2.5:1.5b'}]
    if reverse: rows.reverse()
    roles=catalog_roles(rows)
    assert roles=={'qwen2.5:1.5b':'TEXT_GENERATION'}
    assert choose_model(roles,'FAST','alias:latest')=='qwen2.5:1.5b'
    assert not catalog_roles(rows[:0])
    assert catalog_roles(None)=={}


@pytest.mark.parametrize("reverse",[False,True])
def test_c3_duplicate_residency_cannot_promote_large_coder(reverse):
    from neural_specialist import resident_inventory,choose_coder
    small,large='qwen2.5-coder:3b','qwen2.5-coder:7b'
    rows=[{'name':large,'size':200,'size_vram':200,'context_length':8192},
          {'model':large,'size':200,'size_vram':0,'context_length':8192}]
    if reverse: rows.reverse()
    observed=resident_inventory({'models':rows})
    assert large not in observed
    assert choose_coder([small,large],'BALANCED',observed,4096)==small


def test_c3_malformed_duplicate_residency_is_not_positive_evidence():
    from neural_specialist import resident_inventory
    row={'name':'alias','size':100,'size_vram':100,'context_length':4096}
    assert resident_inventory({'models':[row,{'name':'alias'}]})=={}
    assert resident_inventory({'models':[row]})['alias']['placement']=='GPU'
    assert catalog_roles([{'name':' '},{'name':'valid'}])=={'valid':'UNKNOWN'}


def test_c3_same_catalog_evidence_reaches_daily_and_benchmark_selectors():
    from adaptive_model_policy import select_model
    from neural_specialist import choose_coder
    rows=[{'name':'qwen2.5:1.5b','capabilities':['embedding']},
          {'name':'qwen2.5:0.5b','capabilities':['completion']},
          {'name':'qwen2.5-coder:7b','capabilities':['tools']},
          {'name':'qwen2.5-coder:3b','capabilities':['completion']},
          {'name':'all-minilm:latest','capabilities':['completion']}]
    roles=catalog_roles(rows)
    assert choose_model(roles,'FAST','qwen2.5:1.5b')=='qwen2.5:0.5b'
    assert select_model('FAST',roles)['model']=='qwen2.5:0.5b'
    assert select_model('FAST',roles,override='all-minilm:latest')['model'] is None
    assert choose_coder(roles,'DEEP',{},4096)=='qwen2.5-coder:3b'
    assert choose_model(list(roles),'FAST','qwen2.5:1.5b')=='qwen2.5:1.5b'


def test_c3_benchmark_does_not_generate_when_catalog_excludes_text_model():
    from adaptive_model_policy import benchmark
    from unittest.mock import Mock
    api=Mock(side_effect=[{'version':'fixture'},
        {'models':[{'name':'qwen2.5:1.5b','details':{'family':'bert'}}]}])
    result=benchmark('FAST',api=api)
    assert len(result)==1 and result[0]['status']=='BLOCKED'
    assert [c.args[0] for c in api.call_args_list]==['/api/version','/api/tags']


def test_c3_benchmark_catalog_rejects_duplicate_identities():
    from adaptive_model_policy import catalog
    from unittest.mock import Mock
    api=Mock(side_effect=[{'version':'fixture'},{'models':[
        {'name':'alias','capabilities':['completion']},
        {'name':'alias','capabilities':['embedding']}]}])
    with pytest.raises(ValueError,match='Ambiguous'):
        catalog(api)


@pytest.mark.parametrize('expiry,eligible',[
    ('2026-12-08T16:00:01Z',True),
    ('2026-12-08T16:00:00+00:00',False),
    ('2026-12-08T12:59:59-03:00',False),
    ('2026-12-08T16:01:00',False),
    ('invalid',False),
    (None,False),
])
def test_c3_residency_preference_respects_reported_expiration(expiry,eligible):
    from datetime import datetime,timezone
    from neural_specialist import resident_inventory,choose_coder
    small,large='qwen2.5-coder:3b','qwen2.5-coder:7b'
    payload={'models':[{'name':large,'model':large,'size':200,'size_vram':200,
                        'context_length':8192,'expires_at':expiry}]}
    rows=resident_inventory(payload,now=datetime(2026,12,8,16,tzinfo=timezone.utc))
    assert (large in rows)==eligible
    assert choose_coder([small,large],'BALANCED',rows,4096)==(large if eligible else small)


def test_c3_residency_conflicting_model_identity_never_promotes_specialist():
    from neural_specialist import resident_inventory,choose_coder
    small,large='qwen2.5-coder:3b','qwen2.5-coder:7b'
    rows=resident_inventory({'models':[{'name':large,'model':small,'size':200,
                                        'size_vram':200,'context_length':8192}]})
    assert rows=={}
    assert choose_coder([small,large],'BALANCED',rows,4096)==small


@pytest.mark.parametrize('context',[True,'8192',-1,None,8192.0])
def test_c3_invalid_resident_context_never_promotes_specialist(context):
    from neural_specialist import choose_coder
    small,large='qwen2.5-coder:3b','qwen2.5-coder:7b'
    assert choose_coder([small,large],'BALANCED',
        {large:{'placement':'GPU','context_tokens':context}},4096)==small


def test_c3_benchmark_cost_receipts_and_controlled_transport():
    import json
    from adaptive_model_policy import benchmark,PROBES
    model='qwen2.5:1.5b'
    responses=iter([expected for _,_,expected in PROBES])
    def api(path,payload=None,timeout=5):
        if path=='/api/version':return {'version':'fixture'}
        if path=='/api/tags':return {'models':[{'name':model}]}
        assert path=='/api/generate' and payload['model']==model
        return {'model':model,'response':json.dumps(next(responses)),'done':True,'done_reason':'stop',
                'prompt_eval_count':100,'eval_count':10,'eval_duration':1000000000}
    rows=benchmark('FAST',api=api)
    assert len(rows)==3 and all(r['status']=='PASS_CONTROLLED' for r in rows)
    assert all(r['total_tokens']==110 and r['tokens_per_second']==10 for r in rows)
    assert all(r['reported_model_name_matched'] and not r['model_digest_verified'] for r in rows)


@pytest.mark.parametrize('change',[
    {'model':'different'},{'model':None},{'done_reason':None},
    {'done_reason':'length'},{'eval_count':0},{'eval_count':True},
    {'eval_count':257},{'prompt_eval_count':2048},{'error':'fixture'},
])
def test_c3_benchmark_does_not_accept_invalid_model_or_cost_receipt(change):
    import json
    from adaptive_model_policy import benchmark,PROBES
    model='qwen2.5:1.5b'
    expected=iter([row[2] for row in PROBES])
    def api(path,payload=None,timeout=5):
        if path=='/api/version':return {'version':'fixture'}
        if path=='/api/tags':return {'models':[{'name':model}]}
        return {'model':model,'response':json.dumps(next(expected)),'done':True,'done_reason':'stop',
                'prompt_eval_count':100,'eval_count':10,**change}
    rows=benchmark('FAST',api=api)
    assert rows and all(r['status']=='FAIL' for r in rows)


def test_c3_benchmark_missing_input_count_is_unknown_not_zero():
    import json
    from adaptive_model_policy import benchmark,PROBES
    model='qwen2.5:1.5b'
    expected=iter([row[2] for row in PROBES])
    def api(path,payload=None,timeout=5):
        if path=='/api/version':return {'version':'fixture'}
        if path=='/api/tags':return {'models':[{'name':model}]}
        return {'model':model,'response':json.dumps(next(expected)),'done':True,'done_reason':'stop','eval_count':10}
    rows=benchmark('FAST',api=api)
    assert all(r['status']=='PASS_CONTROLLED' and r['total_tokens'] is None
               and r['reported_context_within_budget'] is None for r in rows)
