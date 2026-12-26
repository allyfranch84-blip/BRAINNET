"""Focal consumer contract tests for the C1 handoff; no desktop or model."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest

from inference_backend import InferenceResult, stream_metadata


def source():
    return ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))


def stream_fragments():
    node=next(n for n in ast.walk(source()) if isinstance(n,ast.FunctionDef)
              and n.name=='_budgeted_conversation')
    reads=[n for n in ast.walk(node) if isinstance(n,ast.If) and
           ast.unparse(n.test)=="fragment['channel'] == 'OPERATIONAL'" and
           any(isinstance(x,ast.Name) and x.id=='reported_input_tokens' and
               isinstance(x.ctx,ast.Store) for x in ast.walk(n))]
    constructors=[n for n in ast.walk(node) if isinstance(n,ast.Call)
                  and isinstance(n.func,ast.Name) and n.func.id=='InferenceResult']
    # Four original consumers plus structured generation. The sixth return is
    # explicitly partial and may not claim a terminal's token counts.
    partial=[n for n in constructors if ast.unparse(n.args[6])=="'timeout_partial'"]
    assert len(partial)==1
    assert all(isinstance(x,ast.Constant) and x.value is None for x in partial[0].args[4:6])
    constructors=[n for n in constructors if n not in partial]
    assert len(reads)==len(constructors)==5
    assert all(isinstance(n.args[5],ast.Name) and n.args[5].id=='reported_input_tokens'
               for n in constructors)
    return reads,constructors


@pytest.mark.parametrize('count,expected',[(0,0),(128,128),(None,None),(True,None),(-1,None),('3',None)])
def test_all_stream_consumers_preserve_input_independently(count,expected):
    reads,constructors=stream_fragments()
    for read in reads:
        ns={'stream_metadata':stream_metadata,'fragment':{'channel':'OPERATIONAL','finish_reason':'stop','input_tokens':count,'output_tokens':7},
            'reported_tokens':None,'reported_input_tokens':None}
        exec(compile(ast.fix_missing_locations(ast.Module(body=read.body,type_ignores=[])),
                     'terminal_contract','exec'),ns)
        assert ns['reported_tokens']==7 and ns['reported_input_tokens']==expected
        assert ns['finish_reason']=='stop'
    for ctor in constructors:
        ns={'InferenceResult':InferenceResult,'budget':NS(task_id='fixture'),'model':'fixture','thinking_chars':0,
            'chunks':['test'],'reported_tokens':7,'reported_input_tokens':expected,'finish_reason':'stop'}
        r=eval(compile(ast.fix_missing_locations(ast.Expression(body=ctor)),'result_contract','eval'),ns)
        assert r.input_tokens==expected and r.output_tokens==7


def memory_consumer(reader,monkeypatch):
    branch=next(n for n in ast.walk(source()) if isinstance(n,ast.If)
                and ast.unparse(n.test)=="p_norm.startswith('/memory read ')")
    node=ast.parse('def consume(prompt_raw,p_norm):\n    pass')
    node.body[0].body=[branch]
    monkeypatch.setitem(sys.modules,'memory_recall',NS(read_record=reader))
    ns={'__file__':__file__,'current_task_budget':NS(get=lambda:'fixture-budget')}
    exec(compile(ast.fix_missing_locations(node),'memory_contract','exec'),ns)
    return ns['consume']


@pytest.mark.parametrize('provenance',[
    {'status':'OBSERVED','route_version':3,'route_spec_sha256':'a'*64},
    {'status':'OBSERVED','route_version':3,'route_spec_sha256':None},
    {'status':'UNAVAILABLE'}])
def test_history_receipt_exposed_without_live_authority(monkeypatch,provenance):
    reader=Mock(return_value={'status':'OBSERVED','label':'fixture','id':'x','payload':'{}',
                             'truncated':False,'route_provenance':provenance})
    cmd='/memory read pdag_nodes x'
    out=memory_consumer(reader,monkeypatch)(cmd,cmd)
    assert out['status']=='OBSERVED' and not out['dispatched']
    assert out['route_provenance']=={**provenance,'live_context_verified':False,'execution_authorized':False}
    assert reader.call_args.kwargs['budget']=='fixture-budget'
    if provenance['status']=='OBSERVED':
        assert 'Versão histórica armazenada: 3' in out['reply']
    else:assert 'indisponível' in out['reply']


def test_inconclusive_read_does_not_expose_provenance(monkeypatch):
    reader=Mock(return_value={'status':'INCONCLUSIVE','route_provenance':{'route_version':3}})
    cmd='/memory read pdag_nodes x'
    out=memory_consumer(reader,monkeypatch)(cmd,cmd)
    assert out['status']=='INCONCLUSIVE' and not out['dispatched']
    assert 'route_provenance' not in out


def generic_consumer():
    import re
    from role_binding import abstract_app_demonstration, substitute_slots
    tree=ast.parse(Path(__file__).with_name('concept_cortex.py').read_text(encoding='utf-8-sig'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)
                and n.name=='instantiate_generic_opening')
    method.decorator_list=[]
    ns=dict(re=re,abstract_app_demonstration=abstract_app_demonstration,substitute_slots=substitute_slots)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method],type_ignores=[])),
                 'generic_consumer','exec'),ns)
    return ns['instantiate_generic_opening']


def generic_fixture():
    from role_binding import abstract_app_demonstration
    feedback={'lambda_obs':1,'ncd_real':.1,'observed_hwnd':77}
    return abstract_app_demonstration([
        {'acao':'HOTKEY','keys':['win'],'feedback':dict(feedback)},
        {'acao':'TYPE','text':'fixture','feedback':dict(feedback)},
        {'acao':'HOTKEY','keys':['enter'],'feedback':dict(feedback)}], 'fixture')


def test_generic_consumer_reuses_one_durable_read_without_mutation(tmp_path):
    from pdag_engine import MyelinatedPDAGEngine
    import sqlite3
    from contextlib import closing
    path=tmp_path/'core1_pdag.db'
    pdag=MyelinatedPDAGEngine(str(path),dim=16,max_nodes=8)
    try:
        template=generic_fixture()
        assert pdag.record_demonstration('trajectory:abrir_app_generico','abrir_app_generico',template)
        assert pdag.flush_pending_writes(5.)
        with closing(sqlite3.connect(path)) as c:before=tuple(c.iterdump())
        provider=Mock(wraps=pdag)
        out=generic_consumer()(provider,'fixture2')
        assert out['pipeline']['passos'][1]['text']=='fixture2'
        assert out['template']['passos'][1]['text']=='{APP_ALVO}'
        provider.find_objective_path.assert_called_once_with('abrir_app_generico',teacher_only=True)
        provider.is_verified_demonstration.assert_not_called()
        provider.find_myelinated_path.assert_not_called()
        with closing(sqlite3.connect(path)) as c:assert tuple(c.iterdump())==before
        assert pdag.apply_user_report_penalty('abrir_app_generico','fixture')['status']=='PENALTY_APPLIED'
        assert generic_consumer()(pdag,'fixture2') is None
    finally:pdag.close()


@pytest.mark.parametrize('bad',[
    {'teacher_verified':False},{'is_myelinated':False},{'route_version':True},
    {'route_spec_sha256':None},{'execution_authorized':True},
    {'context_revalidation_required':False},{'context_key':'other'},
    {'source':'approximate'}])
def test_generic_consumer_refuses_inconsistent_receipt(bad):
    meta={'teacher_verified':True,'is_myelinated':True,'route_version':1,
          'route_spec_sha256':'a'*64,'execution_authorized':False,
          'context_revalidation_required':True,'context_key':'trajectory:abrir_app_generico',
          'source':'exact_objective_read'}
    p=Mock()
    p.find_objective_path.return_value={**generic_fixture(),'__meta__':{**meta,**bad}}
    assert generic_consumer()(p,'fixture2') is None
    p.find_objective_path.assert_called_once_with('abrir_app_generico',teacher_only=True)
    p.find_myelinated_path.assert_not_called()


@pytest.mark.parametrize('variant',['valid','legacy','bool_version','old_version','different_digest',
                                    'different_source','approximate_meta','invalid_meta_version'])
def test_rem_consumer_requires_current_exact_export_receipt(variant):
    from test_rem_procedure_export import _bridge_run_skill
    key='trajectory:rota teste'
    meta={'context_key':key,'source':'exact_objective_read','teacher_verified':True,
          'is_myelinated':True,'execution_authorized':False,'context_revalidation_required':True,
          'route_version':3,'route_spec_sha256':'a'*64}
    steps=[{'acao':'CLICK'}]
    exported={'status':'PROPOSAL_ONLY','mode':'CRYSTALLIZED_ZERO_LLM',
              'intent':'rota teste','payload':{'passos':steps},
              'route_source':key,'route_version':3,'route_spec_sha256':'a'*64}
    if variant=='legacy':
        for keyname in ('route_source','route_version','route_spec_sha256'):exported.pop(keyname)
    elif variant=='bool_version':exported['route_version']=True
    elif variant=='old_version':exported['route_version']=2
    elif variant=='different_digest':exported['route_spec_sha256']='b'*64
    elif variant=='different_source':exported['route_source']='trajectory:other'
    elif variant=='approximate_meta':meta['source']='approximate'
    elif variant=='invalid_meta_version':meta['route_version']=True
    pdag=Mock()
    pdag.find_objective_path.return_value={'passos':steps,'__meta__':meta}
    loader=NS(sync_skills=Mock(return_value={'demo':lambda:exported}))
    r=_bridge_run_skill(NS(skill_loader=loader,pdag=pdag),'demo')
    pdag.find_objective_path.assert_called_once_with('rota teste',teacher_only=True)
    assert not r['ok']
    out=r['result']
    assert not out['executed'] and not out['verified'] and not out['execution_authorized']
    if variant=='valid':
        assert out['status']=='PROPOSAL_ONLY' and out['context_revalidation_required']
        assert out['route_version']==3 and out['route_source']==key
        assert out['route_spec_sha256']=='a'*64
    else:
        assert out['status']=='PROPOSAL_UNAVAILABLE' and 'payload' not in out


def test_old_rem_export_remains_historical_after_identical_relearning(tmp_path):
    from pdag_engine import MyelinatedPDAGEngine
    from skill_loader import DynamicSkillLoader
    from test_rem_procedure_export import export,dump,_bridge_run_skill,_record_verified_fixture
    path=tmp_path/'core1_pdag.db'
    skills=tmp_path/'skills';skills.mkdir()
    pdag=MyelinatedPDAGEngine(str(path),max_nodes=16,dim=16)
    intent='rota teste';key='trajectory:'+intent
    try:
        _record_verified_fixture(pdag,key,intent)
        assert export(pdag,skills)==['rota_teste']
        file=skills/'auto_rota_teste.py';original=file.read_bytes()
        loader=DynamicSkillLoader(skills)
        host=NS(skill_loader=loader,pdag=pdag)
        first=_bridge_run_skill(host,'rota_teste')['result']
        assert first['status']=='PROPOSAL_ONLY'
        assert pdag.apply_user_report_penalty(intent)['status']=='PENALTY_APPLIED'
        _record_verified_fixture(pdag,key,intent)
        current=pdag.find_objective_path(intent,teacher_only=True)
        assert current['passos']==first['payload']['passos']
        assert current['__meta__']['route_version']>first['route_version']
        before=dump(pdag)
        r=_bridge_run_skill(host,'rota_teste')
        assert not r['ok'] and r['result']['status']=='PROPOSAL_UNAVAILABLE'
        assert 'payload' not in r['result']
        assert file.read_bytes()==original and dump(pdag)==before
    finally:pdag.close()


# C1: actual Kernel consumers, using the same transport as the inference backend.
def _c1_local_catalog_consumer(kind, endpoint):
    import json, os, re, time
    from types import SimpleNamespace as NS
    from unittest.mock import Mock
    cls=next(n for n in source().body if isinstance(n,ast.ClassDef) and n.name=='BrainnetBridge')
    ns={'OLLAMA_GENERATE_URL':endpoint+'/api/generate','json':json,'os':os,'re':re,'time':time,
        'logger':Mock(),'urllib':NS(request=NS(urlopen=Mock(side_effect=AssertionError('legacy transport')))),
        '_save_app_config':Mock(side_effect=AssertionError('no write'))}
    if kind=='manual':
        node=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_manual_capability_command')
        exec(compile(ast.Module(body=[node],type_ignores=[]),'local_catalog_manual','exec'),ns)
        return lambda:ns[node.name](NS(),'/modelo listar','/modelo listar'),ns
    if kind=='status':
        block=next(n for n in ast.walk(cls) if isinstance(n,ast.If)
                   and ast.unparse(n.test)=="p_norm in ('/motor status', '/inference status')")
        node=ast.parse('def consume(self,p_norm):\n    pass')
        node.body[0].body=[block]
        exec(compile(ast.fix_missing_locations(node),'local_catalog_status','exec'),ns)
        return lambda:ns['consume'](NS(_kernel=NS()),'/motor status'),ns
    method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_budgeted_conversation')
    block=next(n for n in method.body if isinstance(n,ast.If)
               and "settings.get('automatic')" in ast.unparse(n.test))
    from adaptive_resource_controller import BudgetExhausted
    ns['BudgetExhausted']=BudgetExhausted
    ns.update(self=NS(_kernel=NS(minimal_mode=True)),settings={'automatic':True},
              vehicle_model=None,visual_generation=False,structured_intent=False,vehicle_stage=None,
              budget=NS(deadline_monotonic=time.monotonic()+10,reasoning_mode='BALANCED',
                        cancellation_event=NS(is_set=lambda:False),check_active=Mock()),
              model='qwen2.5:1.5b',model_roles={},specialist_role='GENERAL',
              specialist_question='escreva código Python',residency_before=None,limits={'num_ctx':4096})
    def run():
        exec(compile(ast.Module(body=[block],type_ignores=[]),'local_catalog_auto','exec'),ns)
        return ns
    return run,ns


@pytest.mark.parametrize('kind',['manual','status','auto'])
@pytest.mark.parametrize('endpoint',['http://example.invalid:11435','http://user:pass@127.0.0.1:11435','http://127.0.0.1:11435/wrong'])
def test_c1_catalog_rejects_nonlocal_or_malformed_endpoint(monkeypatch,kind,endpoint):
    import inference_backend
    factory=Mock(side_effect=AssertionError('no transport before endpoint validation'))
    monkeypatch.setattr(inference_backend,'local_http_opener',factory)
    run,ns=_c1_local_catalog_consumer(kind,endpoint)
    out=run()
    if kind=='auto':
        assert out['model']=='qwen2.5:1.5b' and out['model_roles']=={}
        ns['logger'].warning.assert_called_once()
    else:
        assert out['status']=='UNAVAILABLE'
    factory.assert_not_called()
    ns['urllib'].request.urlopen.assert_not_called()
    ns['_save_app_config'].assert_not_called()


def test_c1_auto_catalog_and_residency_share_local_transport(monkeypatch):
    import io,json,inference_backend
    endpoint='http://127.0.0.1:11435'
    catalog={'models':[{'name':'qwen2.5:1.5b'},{'name':'qwen2.5-coder:3b'},{'name':'qwen2.5-coder:7b'}]}
    residency={'models':[{'name':'qwen2.5-coder:7b','size':100,'size_vram':100,'context_length':8192}]}
    opener=Mock(side_effect=[io.BytesIO(json.dumps(catalog).encode()),io.BytesIO(json.dumps(residency).encode())])
    factory=Mock(return_value=opener)
    monkeypatch.setattr(inference_backend,'local_http_opener',factory)
    run,ns=_c1_local_catalog_consumer('auto',endpoint)
    out=run()
    assert out['model']=='qwen2.5-coder:7b' and out['specialist_role']=='CODING'
    assert out['residency_before']['placement']=='GPU'
    factory.assert_called_once_with()
    assert [c.args[0] for c in opener.call_args_list]==[endpoint+'/api/tags',endpoint+'/api/ps']
    assert 0<opener.call_args_list[0].kwargs['timeout']<=2
    assert 0<opener.call_args_list[1].kwargs['timeout']<=.35
    ns['urllib'].request.urlopen.assert_not_called()


@pytest.mark.parametrize('kind',['manual','status'])
def test_c1_manual_and_status_catalog_use_local_transport(monkeypatch,kind):
    import io,json,inference_backend
    endpoint='http://127.0.0.1:11435'
    monkeypatch.setenv('BRAINNET_MOTOR_MODEL','qwen2.5:1.5b')
    opener=Mock(return_value=io.BytesIO(json.dumps({'models':[{'name':'qwen2.5:1.5b'}]}).encode()))
    factory=Mock(return_value=opener)
    monkeypatch.setattr(inference_backend,'local_http_opener',factory)
    run,ns=_c1_local_catalog_consumer(kind,endpoint)
    out=run()
    assert out['status']=='AVAILABLE'
    if kind=='status':
        assert out['catalog_observed'] and not out['inference_verified'] and not out['dispatched']
    factory.assert_called_once_with()
    opener.assert_called_once_with(endpoint+'/api/tags',timeout=3)
    ns['urllib'].request.urlopen.assert_not_called()
    ns['_save_app_config'].assert_not_called()


@pytest.mark.parametrize('boundary',['tags','ps'])
def test_c1_auto_catalog_rejects_results_after_cancellation(monkeypatch,boundary):
    import io,json,time,threading,inference_backend
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,BudgetExhausted
    endpoint='http://127.0.0.1:11435'
    cancel=threading.Event()
    budget=SharedTaskBudget('catalog-fixture','BALANCED',time.monotonic()+60,cancel,ExecutionLimits(1,0,0,0))
    catalog={'models':[{'name':'qwen2.5:1.5b'},{'name':'qwen2.5-coder:7b'}]}
    residency={'models':[{'name':'qwen2.5-coder:7b','size':100,'size_vram':100,'context_length':8192}]}
    def open_fixture(url,timeout):
        assert url in (endpoint+'/api/tags',endpoint+'/api/ps')
        packet=catalog if url.endswith('/tags') else residency
        if url.endswith('/'+boundary):
            class Response(io.BytesIO):
                def read(self,*args):
                    data=super().read(*args)
                    cancel.set()
                    return data
            return Response(json.dumps(packet).encode())
        return io.BytesIO(json.dumps(packet).encode())
    opener=Mock(side_effect=open_fixture)
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:opener)
    run,ns=_c1_local_catalog_consumer('auto',endpoint)
    ns['budget']=budget
    with pytest.raises(BudgetExhausted):run()
    assert opener.call_count==(1 if boundary=='tags' else 2)
    assert ns['specialist_role']=='GENERAL' and ns['residency_before'] is None
    if boundary=='tags':assert ns['model_roles']=={}
    ns['logger'].warning.assert_not_called()


def test_c1_auto_consumers_preserve_observed_roles_through_selection(monkeypatch):
    import io,json,inference_backend,conversation_policy,neural_specialist
    endpoint='http://127.0.0.1:11435'
    catalog={'models':[{'name':'qwen2.5:1.5b'},{'name':'qwen2.5-coder:3b'},
                       {'name':'qwen2.5-coder:7b','capabilities':['embedding']}]}
    residency={'models':[{'name':'qwen2.5-coder:7b','size':100,'size_vram':100,'context_length':8192}]}
    opener=Mock(side_effect=[io.BytesIO(json.dumps(catalog).encode()),io.BytesIO(json.dumps(residency).encode())])
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:opener)
    choose=Mock(wraps=conversation_policy.choose_model)
    coder=Mock(wraps=neural_specialist.choose_coder)
    monkeypatch.setattr(conversation_policy,'choose_model',choose)
    monkeypatch.setattr(neural_specialist,'choose_coder',coder)
    run,ns=_c1_local_catalog_consumer('auto',endpoint)
    out=run()
    assert out['model']=='qwen2.5-coder:3b'
    assert out['model_roles']['qwen2.5-coder:7b']=='EMBEDDING_ONLY'
    assert choose.call_args.args[0] is out['model_roles']
    assert coder.call_args.args[0] is out['model_roles']
    assert out['residency_before'] is None and opener.call_count==2


@pytest.mark.parametrize('effort,expected',[('FAST','qwen2.5-coder:3b'),('DEEP','qwen2.5-coder:7b')])
def test_c1_coder_skips_unused_residency_probe(monkeypatch,effort,expected):
    import io,json,inference_backend,neural_specialist
    endpoint='http://127.0.0.1:11435'
    catalog={'models':[{'name':'qwen2.5:1.5b'},{'name':'qwen2.5-coder:3b'},{'name':'qwen2.5-coder:7b'}]}
    opener=Mock(return_value=io.BytesIO(json.dumps(catalog).encode()))
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:opener)
    inventory=Mock(side_effect=AssertionError('no residency needed'))
    monkeypatch.setattr(neural_specialist,'resident_inventory',inventory)
    run,ns=_c1_local_catalog_consumer('auto',endpoint)
    ns['budget'].reasoning_mode=effort
    out=run()
    assert out['model']==expected and out['specialist_role']=='CODING'
    assert out['residency_before'] is None
    assert opener.call_count==1 and opener.call_args.args==(endpoint+'/api/tags',)
    inventory.assert_not_called()


def test_c1_general_question_avoids_residency_probe(monkeypatch):
    import io,json,inference_backend
    endpoint='http://127.0.0.1:11435'
    opener=Mock(return_value=io.BytesIO(json.dumps({'models':[{'name':'qwen2.5:1.5b'}]}).encode()))
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:opener)
    run,ns=_c1_local_catalog_consumer('auto',endpoint)
    ns['specialist_question']='O que é uma árvore?'
    out=run()
    assert out['model']=='qwen2.5:1.5b' and out['specialist_role']=='GENERAL'
    assert out['residency_before'] is None and opener.call_count==1
    assert opener.call_args.args==(endpoint+'/api/tags',)


@pytest.mark.parametrize('cancelled',[False,True])
def test_c1_memory_concept_uses_task_budget_with_real_history(tmp_path,monkeypatch,cancelled):
    import time
    from threading import Event
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
    import experience_journal
    from test_memory_recall import _stored_experience
    path,ident=_stored_experience(tmp_path)
    before=path.read_bytes()
    event=Event()
    if cancelled:event.set()
    budget=SharedTaskBudget('concept-fixture','BALANCED',time.monotonic()+60,event,ExecutionLimits(1,0,0,0))
    describe=Mock(wraps=experience_journal.describe_experience)
    monkeypatch.setattr(experience_journal,'describe_experience',describe)
    branch=next(n for n in ast.walk(source()) if isinstance(n,ast.If)
                and ast.unparse(n.test)=="p_norm.startswith('/memory concept ')")
    node=ast.parse('def consume(prompt_raw,p_norm):\n    pass')
    node.body[0].body=[branch]
    ns={'__file__':str(tmp_path/'BRAINNET.py'),'current_task_budget':NS(get=lambda:budget)}
    exec(compile(ast.fix_missing_locations(node),'concept_contract','exec'),ns)
    command='/memory concept '+ident
    out=ns['consume'](command,command)
    describe.assert_called_once_with(tmp_path,ident,budget=budget)
    assert out['dispatched'] is False and out['concept']['execution_authorized'] is False
    if cancelled:
        assert out['status']=='CANCELLED_OR_EXPIRED'
        assert 'stages' not in out['concept'] and 'Disponibilizar janela' not in out['reply']
    else:
        assert out['status']=='OBSERVED' and out['concept']['stages']==['Disponibilizar janela']
        assert out['concept']['goal_verified'] is False
    assert path.read_bytes()==before


@pytest.mark.parametrize('rows,expected,role',[
    ([{'name':'fixture:latest','capabilities':['embedding']}],'UNAVAILABLE','EMBEDDING_ONLY'),
    ([{'name':'fixture:latest','capabilities':['tools']}],'UNAVAILABLE','NO_COMPLETION'),
    ([{'name':'fixture:latest','capabilities':['completion']},{'name':'fixture:latest','capabilities':['embedding']}],'UNAVAILABLE',None),
    ([{'name':'fixture:latest'}],'AVAILABLE','UNKNOWN'),
    ([{'name':'fixture:latest','capabilities':['completion']}],'AVAILABLE','TEXT_GENERATION'),
    ([], 'UNAVAILABLE',None),
])
def test_c1_fallback_motor_status_distinguishes_catalog_from_inference(monkeypatch,rows,expected,role):
    import io,json,inference_backend
    endpoint='http://127.0.0.1:11435'
    monkeypatch.setenv('BRAINNET_MOTOR_MODEL','fixture:latest')
    opener=Mock(return_value=io.BytesIO(json.dumps({'models':rows}).encode()))
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:opener)
    run,ns=_c1_local_catalog_consumer('status',endpoint)
    result=run()
    assert result['status']==expected and result['selected_role']==role
    assert result['catalog_observed'] is True and result['inference_verified'] is False
    assert result['dispatched'] is False and 'Inferência não testada' in result['reply']
    opener.assert_called_once_with(endpoint+'/api/tags',timeout=3)
    ns['_save_app_config'].assert_not_called()


@pytest.mark.parametrize('kind',['manual','status'])
@pytest.mark.parametrize('when',['before','response','error'])
def test_c1_explicit_catalog_respects_task_budget(monkeypatch,kind,when):
    import io,json,time,threading,inference_backend
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,BudgetExhausted,current_task_budget
    endpoint='http://127.0.0.1:11435'
    cancel=threading.Event()
    budget=SharedTaskBudget('manual-catalog-fixture','BALANCED',time.monotonic()+2,cancel,ExecutionLimits(1,0,0,0))
    if when=='before':cancel.set()
    def open_fixture(url,timeout):
        assert url==endpoint+'/api/tags' and 0<timeout<=2
        if when=='error':
            cancel.set()
            raise OSError('fixture')
        class Response(io.BytesIO):
            def read(self,*args):
                data=super().read(*args)
                cancel.set()
                return data
        return Response(json.dumps({'models':[{'name':'qwen2.5:1.5b'}]}).encode())
    opener=Mock(side_effect=open_fixture)
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:opener)
    run,ns=_c1_local_catalog_consumer(kind,endpoint)
    token=current_task_budget.set(budget)
    try:
        with pytest.raises(BudgetExhausted):run()
    finally:current_task_budget.reset(token)
    assert opener.call_count==(0 if when=='before' else 1)
    ns['_save_app_config'].assert_not_called()


def test_c1_manual_model_selection_never_writes_after_catalog_cancel(monkeypatch):
    import io,json,time,threading,inference_backend
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,BudgetExhausted,current_task_budget
    cancel=threading.Event()
    budget=SharedTaskBudget('manual-use-fixture','BALANCED',time.monotonic()+60,cancel,ExecutionLimits(1,0,0,0))
    class Response(io.BytesIO):
        def read(self,*args):
            data=super().read(*args)
            cancel.set()
            return data
    opener=Mock(return_value=Response(json.dumps({'models':[{'name':'qwen2.5:1.5b'}]}).encode()))
    monkeypatch.setattr(inference_backend,'local_http_opener',lambda:opener)
    _,ns=_c1_local_catalog_consumer('manual','http://127.0.0.1:11435')
    ns['_load_app_config']=Mock(side_effect=AssertionError('no config read after cancellation'))
    token=current_task_budget.set(budget)
    try:
        with pytest.raises(BudgetExhausted):
            ns['_manual_capability_command'](NS(),'/modelo usar qwen2.5:1.5b','/modelo usar qwen2.5:1.5b')
    finally:current_task_budget.reset(token)
    ns['_load_app_config'].assert_not_called()
    ns['_save_app_config'].assert_not_called()


@pytest.mark.parametrize('boundary',['context','backend','event'])
def test_c1_inference_preparation_does_not_leave_running_reservation(monkeypatch,boundary):
    import time,threading,operational_self
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,BudgetExhausted
    from inference_backend import InferenceTimeout
    method=next(n for n in ast.walk(source()) if isinstance(n,ast.FunctionDef)
                and n.name=='_budgeted_conversation')
    # Execute the actual preparation and reservation/try boundary, stopping
    # before the request path. Exercise real shared budget bookkeeping.
    start=next(i for i,n in enumerate(method.body) if isinstance(n,ast.If)
               and ast.unparse(n.test)=="not structured_intent and (not visual_generation) and (vehicle_stage in (None, 'chat_direct', 'chat_quality'))")
    stop=next(i for i in range(start,len(method.body)) if isinstance(method.body[i],ast.Try))
    guarded=method.body[stop]
    emit=next(i for i,n in enumerate(guarded.body) if isinstance(n,ast.Expr)
              and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=='self._push_event')
    guarded.body=guarded.body[:emit+1]
    budget=SharedTaskBudget('prepare-fixture','BALANCED',time.monotonic()+60,threading.Event(),ExecutionLimits(1,1,0,100))
    def failure(*args,**kwargs):raise RuntimeError('fixture failure')
    monkeypatch.setattr(operational_self,'model_context',failure if boundary=='context' else lambda *_:'fixture')
    backend=Mock(side_effect=failure if boundary=='backend' else lambda *_:NS())
    import uuid
    monkeypatch.setattr('inference_backend.supervised_conversation_backend',backend)
    event=Mock(side_effect=failure if boundary=='event' else lambda *_:None)
    ns=dict(budget=budget,limits={'num_predict':25},structured_intent=False,visual_generation=False,
            vehicle_stage=None,settings={'profile':'PADRAO'},self=NS(_push_event=event,_kernel=NS()),prompt='question',
            uuid=uuid,cpu_profile=None,residency_policy={},
            model='fixture',specialist_role='GENERAL',residency_before=None,HTTPInferenceBackend=backend,
            OLLAMA_GENERATE_URL='http://127.0.0.1:11435/api/generate',time=time,return_result=True,
            BudgetExhausted=BudgetExhausted,InferenceTimeout=InferenceTimeout)
    # The exception handler contains a return for partial responses.
    # Preserve its function scope, including the prompt argument.
    wrapper=ast.parse('def consume(prompt):\n    pass')
    wrapper.body[0].body=method.body[start:stop+1]
    exec(compile(ast.fix_missing_locations(wrapper),'prepare_reservation','exec'),ns)
    with pytest.raises(RuntimeError,match='fixture failure'):
        ns['consume'](ns['prompt'])
    operations=list(budget._operations.values())
    if boundary=='event':
        assert len(operations)==1 and operations[0]['status']=='REMOTE_UNCONFIRMED'
        assert budget.inference_calls_used==1
    else:
        assert operations==[] and budget.inference_calls_used==0


def _c1_cost_budget():
    import time,threading
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
    return SharedTaskBudget('cost-fixture','BALANCED',time.monotonic()+60,threading.Event(),ExecutionLimits(1,5,0,500))


def test_c1_cost_complete_only_when_every_neural_receipt_is_complete():
    b=_c1_cost_budget()
    a=b.begin_inference(estimated_tokens=40)
    c=b.begin_inference(estimated_tokens=40)
    b.finish_inference(a,reported_tokens=0,reported_input_tokens=12)
    b.finish_inference(c,reported_tokens=7,reported_input_tokens=0)
    tool=b.begin_tool('fixture-source')
    b.finish_inference(tool,reported_tokens=999,reported_input_tokens=999)
    s=b.snapshot()
    assert s['token_usage']=={'estimated':80,'reported':7}
    cost=s['neural_cost']
    assert cost['complete'] and cost['total_tokens']==19
    assert cost['input_subtotal']==12 and cost['output_subtotal']==7
    assert cost['input_reported_operations']==cost['output_reported_operations']==2
    assert cost['tool_operations']==1 and cost['inference_operations']==2
    assert s['operations'][a]['output_tokens']==0 and s['operations'][c]['input_tokens']==0


def test_c1_cost_unconfirmed_receipts_never_double_count():
    b=_c1_cost_budget()
    op=b.begin_inference(estimated_tokens=50)
    b.finish_inference(op,reported_tokens=8,confirmed=False)
    b.finish_inference(op,reported_tokens=9,reported_input_tokens=14,confirmed=False)
    assert b.snapshot()['neural_cost']['total_tokens'] is None
    assert b.snapshot()['neural_cost']['unconfirmed_operations']==1
    b.finish_inference(op,reported_tokens=8,reported_input_tokens=14)
    b.finish_inference(op,reported_tokens=999,reported_input_tokens=999)
    s=b.snapshot()
    assert s['token_usage']['reported']==8
    assert s['neural_cost']['complete'] and s['neural_cost']['total_tokens']==22
    assert s['inflight']==0


@pytest.mark.parametrize('bad',[None,True,-1,'5',2.5])
def test_c1_cost_unknown_is_not_zero(bad):
    b=_c1_cost_budget()
    op=b.begin_inference(estimated_tokens=20)
    b.finish_inference(op,reported_tokens=0,reported_input_tokens=bad)
    s=b.snapshot()
    assert s['token_usage']['reported']==0
    assert s['neural_cost']['output_subtotal']==0
    assert s['neural_cost']['input_subtotal'] is None
    assert not s['neural_cost']['complete'] and s['neural_cost']['total_tokens'] is None


def test_c1_cost_untracked_reservation_and_running_op_are_incomplete():
    b=_c1_cost_budget()
    op=b.begin_inference(estimated_tokens=10)
    assert b.snapshot()['neural_cost']['unconfirmed_operations']==1
    b.finish_inference(op,reported_tokens=1,reported_input_tokens=2)
    b.reserve('inference',estimated_tokens=10)
    cost=b.snapshot()['neural_cost']
    assert cost['untracked_inference_reservations']==1
    assert not cost['complete'] and cost['total_tokens'] is None


def test_c1_kernel_finalizers_forward_both_reported_counts():
    nodes=[n for n in ast.walk(source()) if isinstance(n,ast.Call)
           and isinstance(n.func,ast.Attribute) and n.func.attr=='finish_inference'
           and any(k.arg=='reported_tokens' for k in n.keywords)]
    # Two ordinary completions, one embedding operation and one failure
    # path with a possible partial terminal. Account for every call.
    assert len(nodes)==4
    assert sum('result.' in ast.unparse(n) or 'getattr(result,' in ast.unparse(n) for n in nodes)==2
    assert sum('r.input_tokens' in ast.unparse(n) for n in nodes)==1
    assert sum('terminal' in ast.unparse(n) for n in nodes)==1
    for n in nodes:
        b=_c1_cost_budget()
        op=b.begin_inference(estimated_tokens=25)
        ns={'budget':b,'operation':op,'operation_id':op,'result':NS(input_tokens=18,output_tokens=4),
            'r':NS(input_tokens=18),'terminal':{'input_tokens':18,'output_tokens':4}}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[ast.Expr(value=n)],type_ignores=[])),
                     'cost_consumer','exec'),ns)
        expected=18 if 'r.input_tokens' in ast.unparse(n) else 22
        assert b.snapshot()['neural_cost']['total_tokens']==expected


@pytest.mark.parametrize('evidence,action,expected,stage,receipt_status',[
    ('missing','focus_field','TARGET_REQUIRED','FUNCTIONAL_REOBSERVATION','UNAVAILABLE'),
    ('generic','focus_field','TARGET_REQUIRED','FUNCTIONAL_REOBSERVATION','COMPATIBLE_HYPOTHESIS'),
    ('unbound','move_to_control','TARGET_REQUIRED','FUNCTIONAL_REOBSERVATION','UNAVAILABLE'),
    ('conflict','focus_field','TARGET_REQUIRED','FUNCTIONAL_CONFLICT','CONFLICT'),
    ('missing','locate_control','OBSERVED','VISUAL_LOCATION','UNAVAILABLE'),
    ('generic','locate_control','OBSERVED','VISUAL_LOCATION','COMPATIBLE_HYPOTHESIS'),
    ('exact','focus_field','EFFECT_VERIFIED','UIA_FOCUS','EXACT_CONCEPT_HYPOTHESIS'),
    ('native_changed','focus_field','TARGET_REQUIRED','FUNCTIONAL_REOBSERVATION','EXACT_CONCEPT_HYPOTHESIS'),
])
def test_c1_visual_functional_reobservation_gate(monkeypatch,evidence,action,expected,stage,receipt_status):
    import desktop_visual_grounding as visual
    import situated_desktop_intent as native
    import situated_scene_context as scene
    from test_kernel_k04d_functional_scene import fixture,bridge_method
    w,rows,c=fixture()
    control=c['c0']
    b=NS(_kernel=NS(vision=Mock()),_move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED',
        'own_cursor':{'window_position_verified':True,'physical_input_dispatched':False,'after':control['point']}}))
    observation={'status':'VISUAL_CANDIDATE','box':control['rect'],'point':control['point'],
                 'role':'text_entry','concept':'message_composer'}
    monkeypatch.setenv('BRAINNET_UI_CONCEPT_SCHEMAS','0')
    monkeypatch.setattr(visual,'locate',Mock(return_value=observation))
    monkeypatch.setattr(visual,'revalidate',lambda *a,**k:True)
    monkeypatch.setattr(visual,'bind_native_field',lambda *a:None if evidence=='unbound' else control)
    concept={'generic':'text_entry','conflict':'search_query','exact':'message_composer','native_changed':'message_composer'}.get(evidence)
    fresh=Mock(return_value=None if concept is None else {'concept':concept,'evidence':[]})
    monkeypatch.setattr(scene,'reobserve_native_function',fresh)
    check=Mock(side_effect=[{'status':'TARGET_INVALID' if evidence=='native_changed' else 'TARGET_OBSERVED'},
                            {'status':'EFFECT_VERIFIED','effect_verified':True,'focus_requested':True}])
    monkeypatch.setattr(native,'native_control',check)
    method=bridge_method(monkeypatch,'_visual_desktop_target')
    plan={'action':action,'target':'barra de chat','target_role':'text_entry','target_concept':'message_composer','monitor':''}
    budget=_c1_cost_budget()
    out=method(b,w,{'m0':{'rect':w['rect']}},plan,{},budget)
    assert out['status']==expected and out['situated_stage']==stage
    receipt=out['situated_goal']
    assert receipt['functional_reobservation']==receipt_status
    if evidence in ('exact','native_changed'):
        assert receipt['functional_fusion']['reobserved'] is True
        assert receipt['functional_fusion']['semantic_verified'] is False
        assert receipt['functional_fusion']['action_authorized'] is False
    else:
        assert 'functional_fusion' not in receipt
    if evidence=='exact':
        b._move_desktop_cursor.assert_called_once()
        assert out['dispatched'] is True and check.call_count==2
    else:
        b._move_desktop_cursor.assert_not_called()
        assert out['dispatched'] is False
        assert all(not call.kwargs.get('focus') for call in check.call_args_list)


def test_c1_visual_reobservation_cancellation_never_reaches_effect(monkeypatch):
    import desktop_visual_grounding as visual
    import situated_desktop_intent as native
    import situated_scene_context as scene
    from adaptive_resource_controller import BudgetExhausted
    from test_kernel_k04d_functional_scene import fixture,bridge_method
    w,rows,c=fixture()
    control=c['c0']
    budget=_c1_cost_budget()
    b=NS(_kernel=NS(vision=Mock()),_move_desktop_cursor=Mock())
    monkeypatch.setenv('BRAINNET_UI_CONCEPT_SCHEMAS','0')
    monkeypatch.setattr(visual,'locate',Mock(return_value={'status':'VISUAL_CANDIDATE','box':control['rect'],
                        'point':control['point'],'role':'text_entry','concept':'message_composer'}))
    monkeypatch.setattr(visual,'revalidate',lambda *a,**k:True)
    monkeypatch.setattr(visual,'bind_native_field',lambda *a:control)
    def expire(*args):
        budget.cancellation_event.set()
        return {'concept':'message_composer','evidence':[]}
    monkeypatch.setattr(scene,'reobserve_native_function',expire)
    check=Mock()
    monkeypatch.setattr(native,'native_control',check)
    method=bridge_method(monkeypatch,'_visual_desktop_target')
    plan={'action':'focus_field','target':'barra de chat','target_role':'text_entry','target_concept':'message_composer','monitor':''}
    with pytest.raises(BudgetExhausted):
        method(b,w,{'m0':{'rect':w['rect']}},plan,{},budget)
    b._move_desktop_cursor.assert_not_called()
    check.assert_not_called()
