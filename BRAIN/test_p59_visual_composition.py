import json
import pytest
from visual_scene import parse_generated_visual, visual_failure_code
from visual_composition import _fits,_disjoint

def obj(ident,parent='',label='',frame='ellipse',color='blue',width=100,height=100,anchor='auto',parts=None):
    return dict(id=ident,parent=parent,label=label,frame=frame,color=color,width=width,height=height,
                anchor=anchor,parts=[] if parts is None else parts)

def proposal(objects):
    return json.dumps({'explanation':'Estrutura composta.','visual':{'type':'assembly','title':'Teste','objects':objects}})

def test_composite_objects_are_contained_and_labels_are_attached():
    nodes=[obj('root'),obj('a','root','Componente A',width=36,height=30,anchor='left'),
           obj('b','root','Componente B',width=26,height=22,anchor='right',parts=[
               {'kind':'curve','x1':100,'y1':200,'cx':500,'cy':600,'x2':900,'y2':200,'color':'ink'}]),
           obj('c','a','Parte interna',width=28,height=28,anchor='center')]
    _,spec,graph=parse_generated_visual(proposal(nodes),return_graph=True)
    boxes={n['id']:n['box'] for n in graph['objects']}
    assert _fits(boxes['a'],boxes['root'],'ellipse') and _fits(boxes['b'],boxes['root'],'ellipse')
    assert _fits(boxes['c'],boxes['a'],'ellipse') and _disjoint(boxes['a'],boxes['b'],0)
    assert spec['type']=='scene' and any(r[0]=='curve' for r in spec['shapes'])
    assert {a['object_id'] for a in graph['annotations']}=={'a','b','c'}
    assert graph['declared_containment_checked'] and not graph['conceptual_fidelity_verified']
    assert graph['label_layout_clear']
    assert parse_generated_visual(proposal(nodes))[1]==spec

def test_unfit_objects_do_not_silently_escape_or_shrink():
    with pytest.raises(ValueError) as caught:
        parse_generated_visual(proposal([obj('root'),obj('child','root',width=100,height=100)]))
    assert visual_failure_code(caught.value)=='CONTAINMENT_LAYOUT_UNSATISFIED'

def test_invalid_parent_and_disconnected_cycle():
    for nodes in ([obj('root'),obj('a','missing')],[obj('root'),obj('a','b'),obj('b','a')]):
        with pytest.raises(ValueError):parse_generated_visual(proposal(nodes))

def test_local_circle_preserves_aspect_ratio():
    nodes=[obj('root',frame='none',parts=[{'kind':'circle','x':300,'y':200,'size':300,'color':'red'}])]
    _,spec,graph=parse_generated_visual(proposal(nodes),return_graph=True)
    shape=spec['shapes'][0]
    assert shape[0]=='ellipse' and shape[3]==shape[4]
    assert len(spec['shapes'])==1

def test_flat_scene_does_not_create_graph_or_change_geometry():
    raw=json.dumps({'explanation':'Forma.','visual':{'type':'scene','title':'Forma',
        'shapes':[{'kind':'circle','x':350,'y':200,'size':300,'color':'red'}]}})
    _,spec,graph=parse_generated_visual(raw,return_graph=True)
    assert graph is None
    assert spec['shapes']==[['ellipse',350,200,300,300,'red']]


def test_explicit_assembly_route_and_schema_selection():
    from cognitive_artifact_intent import artifact_intent
    from visual_scene import visual_output_schema
    assert artifact_intent('/visual montar estrutura composta').kind=='conceptual_visual'
    schema=visual_output_schema('assembly')['properties']['visual']
    assert schema['properties']['type']['enum']==['assembly']
    assert 'objects' in schema['required']
    raw=json.dumps({'explanation':'Forma.','visual':{'type':'scene','title':'Forma','shapes':[['ellipse',350,200,300,300,'red']]}})
    with pytest.raises(ValueError) as caught:
        parse_generated_visual(raw,required_kind='assembly')
    assert visual_failure_code(caught.value)=='REPRESENTATION_MISMATCH'

def test_flat_opportunity_is_not_triggered_by_simple_geometry():
    from visual_layout import flat_assembly_review
    _,spec=parse_generated_visual(json.dumps({'explanation':'Forma.','visual':{'type':'scene','title':'Forma','shapes':[['ellipse',350,200,300,300,'red']]}}))
    assert flat_assembly_review(spec) is None

def test_labelled_flat_candidate_retries_with_constrained_assembly():
    import time
    from threading import Event
    from types import SimpleNamespace
    from unittest.mock import Mock
    from adaptive_resource_controller import current_task_budget
    from test_v97r22_production import make_bridge
    flat={'explanation':'Estrutura.','visual':{'type':'scene','title':'Estrutura','shapes':[
        ['ellipse',100,100,800,500,'blue'],['ellipse',300,200,100,80,'red'],
        ['ellipse',400,300,100,80,'green'],['ellipse',500,400,100,80,'orange'],
        ['text',350,190,'A','ink',20],['text',450,290,'B','ink',20],['text',550,390,'C','ink',20]]}}
    graph=proposal([obj('root'),obj('a','root','A',width=20,height=20),
        obj('b','root','B',width=20,height=20),obj('c','root','C',width=20,height=20)])
    b=make_bridge()
    b._budgeted_conversation=Mock(side_effect=[SimpleNamespace(text=json.dumps(flat),finish_reason='stop'),
        SimpleNamespace(text=graph,finish_reason='stop')])
    token=current_task_budget.set(SimpleNamespace(cancellation_event=Event(),deadline_monotonic=time.monotonic()+30))
    try:result=b._generate_explanatory_visual('Representação de uma estrutura composta')
    finally:current_task_budget.reset(token)
    assert result['visual_representation_kind']=='assembly'
    assert 'visual_graph' in result
    assert b._budgeted_conversation.call_count==2
    assert b._budgeted_conversation.call_args.kwargs['visual_kind']=='assembly'

def test_failed_hierarchical_revision_keeps_flat_candidate_partial():
    import time
    from threading import Event
    from types import SimpleNamespace
    from unittest.mock import Mock
    from adaptive_resource_controller import current_task_budget
    from test_v97r22_production import make_bridge
    flat={'explanation':'Estrutura.','visual':{'type':'scene','title':'Estrutura','shapes':[
        ['rect',100,100,800,500,'blue'],['ellipse',300,200,100,80,'red'],
        ['ellipse',400,300,100,80,'green'],['ellipse',500,400,100,80,'orange'],
        ['text',350,190,'A','ink',20],['text',450,290,'B','ink',20],['text',550,390,'C','ink',20]]}}
    b=make_bridge()
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text=json.dumps(flat),finish_reason='stop'))
    token=current_task_budget.set(SimpleNamespace(cancellation_event=Event(),deadline_monotonic=time.monotonic()+30))
    try:result=b._generate_explanatory_visual('Representação de uma estrutura composta')
    finally:current_task_budget.reset(token)
    assert result['status']=='VISUAL_PARTIAL'
    assert result['visual_representation_kind']=='scene'
    assert 'REPRESENTATION_MISMATCH' in result['visual_diagnostic']['errors']
    assert b._budgeted_conversation.call_count==2


@pytest.mark.parametrize('kind,required_field',[
    ('scene','shapes'),('diagram','nodes'),('assembly','objects')])
def test_schema_selection_is_independent_of_last_shape_kind(kind,required_field):
    from visual_scene import visual_output_schema
    visual=visual_output_schema(kind)['properties']['visual']
    assert visual['properties']['type']['enum']==[kind]
    assert required_field in visual['required']
    assert 'anyOf' not in visual

def test_automatic_schema_selection_keeps_all_four_representations():
    from visual_scene import visual_output_schema
    branches=visual_output_schema()['properties']['visual']['anyOf']
    assert [branch['properties']['type']['enum'][0] for branch in branches]==['scene','diagram','assembly','relation_map']
    shapes=branches[0]['properties']['shapes']['items']['anyOf']
    text_shape=next(item for item in shapes if item['properties']['kind']['enum']==['text'])
    assert text_shape['properties']['size']['minimum']==14
    assert text_shape['properties']['size']['maximum']==42
    parts=branches[2]['properties']['objects']['items']['properties']['parts']['items']['anyOf']
    assert all(part['properties']['kind']['enum']!=['text'] for part in parts)

def test_schema_rejects_primitive_as_representation():
    from visual_scene import visual_output_schema
    with pytest.raises(ValueError,match='Tipo de proposta desconhecido'):
        visual_output_schema('text')


def test_subunit_detail_is_preserved_as_reported_symbolic_mark():
    nodes=[obj('root'),obj('a','root','Detalhe',width=20,height=20,parts=[
        {'kind':'circle','x':490,'y':340,'size':2,'color':'red'}])]
    _,spec,graph=parse_generated_visual(proposal(nodes),return_graph=True)
    mark=next(row for row in spec['shapes'] if row[0]=='ellipse' and row[-1]=='red')
    assert mark[3:5]==[1,1]
    report=graph['detail_adjustments'][0]
    assert report['object_id']=='a' and report['part_index']==0
    assert report['original_dimensions'][0]<1
    assert report['rendered_dimensions']==[1,1]
    assert graph['objects'][1]['parts'][0][3:5]==[2,2]

def test_subunit_detail_cannot_escape_allocated_box():
    from visual_composition import _resolve_subunit_detail
    row=['ellipse',0,0,.1,.1,'red']
    result,factor=_resolve_subunit_detail(row,(0,0,10,10))
    assert result==row and factor is None
