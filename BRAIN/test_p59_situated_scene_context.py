import json
from situated_scene_context import scene_context
from situated_desktop_intent import prompt_control
from ui_scene_graph import build_scene_graph
from ui_knowledge_graph import build_knowledge_graph

def row(n,kind,box,**extra):
    return {'runtime_id':(1,n),'process_id':20,'control_type':kind,'rect':box,
            'is_offscreen':False,'is_enabled':True,**extra}

def scene_inputs(x=0,y=0,scale=1):
    def box(a,b,c,d):return (x+a*scale,y+b*scale,x+c*scale,y+d*scale)
    window={'hwnd':10,'pid':20,'started':1.,'app':'Unknown.exe','rect':box(0,0,1000,800)}
    rows=[row(1,'PaneControl',box(0,0,1000,800)),
          row(2,'EditControl',box(100,700,800,760),name='private draft',keyboard_focusable=True,is_password=False,value_readonly=False),
          row(3,'ButtonControl',box(810,700,870,760),name='Send'),
          row(4,'DocumentControl',box(100,100,870,650)),
          row(5,'EditControl',box(100,10,200,50),is_password=True,name='secret'),
          row(6,'ButtonControl',box(810,700,870,760))]
    controls={'c0':{'runtime_id':(1,2),'type':'EditControl','name':'input','automation_id':'','roles':['text_entry'],'rect':rows[1]['rect']},
              'c1':{'runtime_id':(1,3),'type':'ButtonControl','name':'send','automation_id':'','roles':['button'],'rect':rows[2]['rect']}}
    return window,rows,controls

def test_relative_scene_and_candidate_identity():
    w,rows,controls=scene_inputs()
    scene=scene_context(w,rows,controls)
    assert not scene['action_authorized']
    field=next(n for n in scene['nodes'] if n['ref']=='c0')
    assert field['box_relative']==[100,875,800,950]
    assert 'text_entry' in field['roles']
    assert 'private draft' not in json.dumps(scene) and 'secret' not in json.dumps(scene)
    w2,r2,c2=scene_inputs(-1800,120,2)
    second=scene_context(w2,r2,c2)
    assert next(n for n in second['nodes'] if n['ref']=='c0')['box_relative']==field['box_relative']
    assert all(not r['causal_verified'] for r in scene['relations'])

def test_equal_geometry_controls_cannot_create_tree_cycles():
    scene=build_scene_graph(app={'hwnd':1,'pid':20},frame={'window_rect':(0,0,100,100)},
          uia=[row(1,'PaneControl',(10,10,90,90)),row(2,'CustomControl',(10,10,90,90))])
    graph=build_knowledge_graph(scene)
    assert len(graph.flatten())==3

def test_prompt_reuses_scene_without_new_action_permissions():
    w,rows,controls=scene_inputs()
    ctx=scene_context(w,rows,controls)
    prompt=prompt_control({'action':'move_to_control','target':'campo','target_role':'text_entry','target_concept':'message_composer'},
                           w,controls,scene_context=ctx)
    assert 'message_composer' in prompt and 'box_relative' in prompt and 'causal_verified' in prompt
    assert 'private draft' not in prompt
