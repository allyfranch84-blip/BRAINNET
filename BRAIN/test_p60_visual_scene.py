import json
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from visual_scene import is_explanatory_visual,parse_generated_visual,extract_optional_visual
from visual_representation import validate_visual,visual_text

def payload():
    return {'explanation':'Um exemplo conceitual.','visual':{'version':1,'type':'scene','title':'Sinapse','shapes':[['rect',10,10,100,100,'blue'],['ellipse',200,10,100,100,'purple'],['arrow',120,60,190,60,'ink'],['text',60,50,'Vesícula','ink',20]]}}

@pytest.mark.parametrize('q',['Crie uma representação visual de uma sinapse','Explique visualmente a sinapse','Explique a sinapse com um diagrama','Representação Visual do Funcionamento de uma Sinapse','/visual criar sinapse'])
def test_visual_intent(q):
    assert is_explanatory_visual(q)

def test_data_chart_and_motor_not_intercepted():
    assert not is_explanatory_visual('Crie um gráfico do PIB do Brasil')
    assert not is_explanatory_visual('abra o Paint')
    assert not is_explanatory_visual('Desenhe um círculo no Paint')
    assert not is_explanatory_visual('Crie um desenho no Paint')
    assert not is_explanatory_visual('Não crie um diagrama')

def test_scene_and_invalid_geometry():
    obj=payload()
    explanation,spec=parse_generated_visual(json.dumps(obj))
    assert spec['type']=='scene' and 'Vesícula' in visual_text(spec)
    obj['visual']['shapes'][0][3]=5000
    with pytest.raises(ValueError):parse_generated_visual(json.dumps(obj))

def test_no_generated_factual_chart():
    obj=payload();obj['visual']['type']='bar_chart'
    with pytest.raises(ValueError):parse_generated_visual(json.dumps(obj))

def test_optional_block_preserves_normal_code():
    fence='\x60'*3
    raw='Explicação.\n'+fence+'brainnet-viz\n'+json.dumps(payload())+'\n'+fence
    text,spec=extract_optional_visual(raw)
    assert spec['type']=='scene' and text=='Explicação.'
    assert extract_optional_visual(fence+'python\nprint(1)\n'+fence)[1] is None

def test_explicit_route_uses_model_then_validated_renderer():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text=json.dumps(payload()),finish_reason='stop'))
    r=b._send_command_impl('Crie uma representação visual de uma sinapse')
    assert r['visual']['type']=='scene' and r['status']=='VISUAL_READY' and not r['dispatched']
    b._budgeted_conversation.assert_called_once()
    b._budgeted_conversation.return_value=SimpleNamespace(text='não posso desenhar',finish_reason='stop')
    assert b._send_command_impl('Crie um diagrama da sinapse')['status']=='VISUAL_INVALID'


def test_conversation_prompt_delegates_visuals_to_dedicated_route():
    from conversation_router import conversation_prompt
    prompt=conversation_prompt('Explique um processo',[])
    _,spec=extract_optional_visual(prompt)
    assert spec is None
    assert 'pedidos visuais têm rota própria' in prompt


def test_representation_without_visual_adjective():
    from cognitive_artifact_intent import artifact_intent
    for q in ('faça a representação de uma paisagem','faça uma representação de uma célula','faça a representação de um edifício'):
        assert is_explanatory_visual(q)
        assert artifact_intent(q).kind=='conceptual_visual'

def test_visual_repair_keeps_original_subject_and_reports_validation():
    from visual_scene import visual_failure_code,repair_visual_prompt
    raw=json.dumps({'visual':{'type':'scene'}})
    try:parse_generated_visual(raw)
    except ValueError as exc:code=visual_failure_code(exc)
    else:assert False
    assert code=='INVALID_EXPLANATION'
    prompt=repair_visual_prompt('Representação de uma molécula',raw,code)
    assert 'Representação de uma molécula' in prompt and code in prompt

def test_visual_retry_repairs_invalid_candidate():
    import time
    from threading import Event
    from adaptive_resource_controller import current_task_budget
    from test_v97r22_production import make_bridge
    b=make_bridge()
    b._budgeted_conversation=Mock(side_effect=[SimpleNamespace(text='invalid',finish_reason='stop'),
        SimpleNamespace(text=json.dumps(payload()),finish_reason='stop')])
    token=current_task_budget.set(SimpleNamespace(cancellation_event=Event(),deadline_monotonic=time.monotonic()+20))
    try:r=b._generate_explanatory_visual('faça uma representação de uma molécula')
    finally:current_task_budget.reset(token)
    assert r['status']=='VISUAL_READY'
    assert r['visual_diagnostic']=={'attempts':2,'errors':['INVALID_JSON']}
    assert 'INVALID_JSON' in b._budgeted_conversation.call_args.args[0]


@pytest.mark.parametrize('text',['Desenhe um círculo vermelho.','Desenhe uma árvore.','Desenhe três figuras diferentes.','Ilustre uma estrutura desconhecida.'])
def test_drawing_intent_is_subject_independent(text):
    from cognitive_artifact_intent import artifact_intent
    assert artifact_intent(text).kind=='conceptual_visual'

def test_drawing_route_preserves_other_output_contracts():
    from cognitive_artifact_intent import artifact_intent
    assert artifact_intent('Desenhe um gráfico do PIB do Brasil').kind=='factual_chart'
    assert artifact_intent('Desenhe uma foto de uma árvore').kind=='image'
    assert artifact_intent('Desenhe um círculo no Paint') is None
    assert artifact_intent('Não desenhe um círculo vermelho') is None

@pytest.mark.parametrize('version',[None,1,'1',1.0])
def test_renderer_compiles_model_draft_version(version):
    obj=payload()
    if version is None:del obj['visual']['version']
    else:obj['visual']['version']=version
    _,spec=parse_generated_visual(json.dumps(obj))
    assert spec['version']==1 and type(spec['version']) is int
    assert spec['shapes']==obj['visual']['shapes']

@pytest.mark.parametrize('version',[2,'2',True,False,'v1',None])
def test_explicit_incompatible_version_is_not_silently_migrated(version):
    obj=payload();obj['visual']['version']=version
    with pytest.raises(ValueError,match='Versão visual inválida'):
        parse_generated_visual(json.dumps(obj))

def test_draft_compiler_does_not_weaken_geometry_or_import_validator():
    obj=payload();del obj['visual']['version']
    with pytest.raises(ValueError,match='Versão visual inválida'):
        validate_visual(obj['visual'])
    obj['visual']['shapes'][0][3]=5000
    with pytest.raises(ValueError,match='Coordenada ou dimensão inválida'):
        parse_generated_visual(json.dumps(obj))

def test_drawing_reaches_renderer_without_situated_motor_classification():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    obj=payload()
    obj['explanation']='Círculo vermelho.'
    obj['visual']={'type':'scene','title':'Círculo vermelho','shapes':[['ellipse',350,200,300,300,'red']]}
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text=json.dumps(obj),finish_reason='stop'))
    result=b._send_command_impl('Desenhe um círculo vermelho.')
    assert result['status']=='VISUAL_READY'
    assert result['visual']['version']==1 and not result['dispatched']
    assert result['visual']['shapes']==obj['visual']['shapes']
    b._budgeted_conversation.assert_not_called()
    assert result['goal_verified'] is False


def test_visual_prompt_does_not_seed_unrequested_content():
    from visual_scene import scene_prompt
    prompt=scene_prompt('Desenhe um círculo vermelho.')
    assert 'Entrada' not in prompt and 'Processo' not in prompt
    assert '10 a 22' not in prompt
    assert '1 a 64 elementos' in prompt
    assert 'Uma única forma basta' in prompt
    assert 'Desenhe um círculo vermelho.' in prompt
    assert 'width' in prompt # named schema attributes, not example content

def test_structural_validation_does_not_claim_goal_fidelity():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    # Intentionally mismatched yet structurally valid model candidate.
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text=json.dumps(payload()),finish_reason='stop'))
    result=b._generate_explanatory_visual('Desenhe um círculo vermelho.')
    assert result['status']=='VISUAL_READY'
    assert result['visual_verification']=={'structure_validated':True,
        'goal_fidelity':'NOT_INDEPENDENTLY_VERIFIED','render_observed':False,'element_count':4}
    b._budgeted_conversation.assert_called_once()


def test_named_shape_compiles_without_model_protocol_or_position_arrays():
    obj={'explanation':'Duas formas.','visual':{'type':'scene','title':'Composição',
        'shapes':[{'kind':'square','x':250,'y':100,'size':500,'color':'green'},
                  {'kind':'circle','x':350,'y':200,'size':300,'color':'blue'}]}}
    _,spec=parse_generated_visual(json.dumps(obj))
    assert spec['shapes']==[['rect',250,100,500,500,'green'],['ellipse',350,200,300,300,'blue']]

def test_named_shape_errors_report_precise_location():
    from visual_scene import visual_failure_code
    obj={'explanation':'Forma.','visual':{'type':'scene','title':'Teste',
        'shapes':[{'kind':'circle','x':350,'y':200,'color':'blue'}]}}
    with pytest.raises(ValueError) as caught:parse_generated_visual(json.dumps(obj))
    assert visual_failure_code(caught.value)=='MISSING_SHAPE_FIELD'
    assert caught.value.path=='visual.shapes[0].size'
    obj['visual']['shapes'][0]['size']=900
    with pytest.raises(ValueError) as caught:parse_generated_visual(json.dumps(obj))
    assert visual_failure_code(caught.value)=='GEOMETRY_OUT_OF_BOUNDS'
    assert caught.value.path=='visual.shapes[0]'

def test_schema_contains_only_conceptual_visuals():
    from visual_scene import visual_output_schema
    schema=visual_output_schema()
    assert schema['required']==['explanation','visual']
    variants=schema['properties']['visual']['anyOf']
    assert [v['properties']['type']['enum'][0] for v in variants]==['scene','diagram','assembly','relation_map']
    assert all('version' not in v['properties'] for v in variants)
    shapes=variants[0]['properties']['shapes']['items']['anyOf']
    assert any(x['properties']['kind']['enum']==['circle'] and 'size' in x['required'] for x in shapes)


def test_visual_limits_are_separate_from_extended_prose():
    from conversation_policy import visual_generation_limits,conversation_generation
    for effort in ('FAST','BALANCED','DEEP'):
        visual=visual_generation_limits(effort)
        assert 0<visual['timeout']<=visual['task_timeout']<=150
        assert visual['num_predict']>=2048
        assert visual['num_ctx']>=visual['num_predict']
    assert visual_generation_limits('BALANCED')['task_timeout']<conversation_generation('BALANCED')['timeout']
    assert visual_generation_limits('DEEP')['task_timeout']<conversation_generation('DEEP')['timeout']
def test_paint_shape_goal_has_no_internal_render_or_fixed_destination():
    from cognitive_artifact_intent import paint_shape_goal

    assert paint_shape_goal('Crie um círculo vermelho no Paint') == {
        'app': 'Paint', 'shape': 'ellipse', 'color': 'red', 'aspect_ratio': 1.0,
    }
    assert paint_shape_goal('Desenhe um quadrado azul no Paint')['shape'] == 'rect'
    assert paint_shape_goal('Crie um círculo vermelho') is None
    assert paint_shape_goal('Não crie um círculo vermelho no Paint') is None
