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
