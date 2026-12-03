from visual_layout import improve_scene_layout,audit_scene

def scene(*shapes):
    return {'version':1,'type':'scene','title':'Teste de composição','shapes':list(shapes)}

def test_single_primitive_is_unchanged():
    spec=scene(['ellipse',350,200,300,300,'red'])
    out,report=improve_scene_layout(spec)
    assert out==spec and report['moved_labels']==[]
    assert report['label_layout_clear']

def test_colliding_labels_relocated_without_moving_shapes_or_changing_text():
    spec=scene(['ellipse',100,100,800,500,'gray'],
        ['ellipse',250,230,100,100,'blue'],
        ['text',300,230,'Componente A','ink',20],
        ['text',305,230,'Componente B','ink',20])
    out,report=improve_scene_layout(spec)
    assert report['before']['label_collision_pairs']==[[2,3]]
    assert report['label_layout_clear'] and report['moved_labels']
    assert out['shapes'][:2]==spec['shapes'][:2]
    for old,new in zip(spec['shapes'][2:],out['shapes'][2:]):
        assert old[3:]==new[3:]
        assert ((old[1]-new[1])**2+(old[2]-new[2])**2)**.5<=2.5*old[5]
    assert spec['shapes'][2][1:3]==[300,230]

def test_intended_containment_is_not_overlap_hint():
    spec=scene(['rect',100,100,600,500,'green'],['ellipse',200,200,100,100,'blue'])
    assert audit_scene(spec)['shape_overlap_hints']==[]

def test_crossing_shapes_are_reported_not_moved():
    spec=scene(['rect',100,100,200,200,'blue'],['ellipse',180,100,200,200,'red'])
    out,report=improve_scene_layout(spec)
    assert out==spec and report['after']['shape_overlap_hints']==[[0,1]]
    assert not report['shape_relationships_verified']

def test_unresolvable_margin_is_explicit():
    spec=scene(['rect',10,10,10,10,'blue'],['text',500,350,'W'*90,'ink',42])
    out,report=improve_scene_layout(spec)
    assert not report['label_layout_clear']
    assert report['after']['label_margin_violations']==[1]
    assert out==spec

def test_integration_preserves_simple_scene_and_reports_layout():
    import json
    from types import SimpleNamespace
    from unittest.mock import Mock
    from test_v97r22_production import make_bridge
    b=make_bridge()
    spec=scene(['ellipse',350,200,300,300,'red'])
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(
        text=json.dumps({'explanation':'Forma.','visual':spec}),finish_reason='stop'))
    result=b._generate_explanatory_visual('Desenhe um círculo vermelho.')
    assert result['visual']==spec
    assert result['visual_layout']['label_layout_clear']
    assert result['visual_verification']['goal_fidelity']=='NOT_INDEPENDENTLY_VERIFIED'
    b._budgeted_conversation.assert_called_once()
