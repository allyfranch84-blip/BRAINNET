"""Compact relational context over the existing UI scene/knowledge graph.

Only fresh, explicitly inspected window rows are inputs. A scene is evidence
for semantic selection, not a learned capability, causal proof or permission.
No persisted labels, values, screenshots, absolute coordinates or model output.
"""
from ui_scene_graph import build_scene_graph
from ui_knowledge_graph import build_knowledge_graph
from situated_desktop_intent import rect,intersection
from control_affordance import roles_for

MAX_NODES=128
MAX_RELATIONS=96

def relative_box(box,bounds):
    l,t,r,b=bounds
    q=intersection(box,bounds)
    if not q:return None
    return [round((q[0]-l)*1000/(r-l)),round((q[1]-t)*1000/(b-t)),
            round((q[2]-l)*1000/(r-l)),round((q[3]-t)*1000/(b-t))]

def scene_context(window,rows,controls):
    bounds=rect(window.get('rect'))
    if not bounds:return None
    selected={}
    for ref,c in controls.items():
        rid=c.get('runtime_id')
        if isinstance(rid,(list,tuple)) and rid:selected[tuple(rid)]=ref
    eligible=[]
    for row in rows:
        if not isinstance(row,dict) or row.get('process_id')!=window.get('pid') or row.get('is_offscreen') is not False or row.get('is_password') is True:continue
        rid=row.get('runtime_id');box=rect(row.get('rect'))
        if not isinstance(rid,(tuple,list)) or not rid or any(type(x) is not int for x in rid) or not box or not intersection(box,bounds):continue
        eligible.append((tuple(rid),row))
    # Preserve candidate nodes first. Keep surrounding observed geometry,
    # with an explicit completeness flag rather than an unbounded prompt.
    eligible.sort(key=lambda pair: (pair[0] not in selected,-(pair[1]['rect'][2]-pair[1]['rect'][0])*(pair[1]['rect'][3]-pair[1]['rect'][1])))
    sanitized=[];by_runtime={};seen=set()
    for rid,row in eligible:
        if rid in seen:continue
        seen.add(rid)
        if len(sanitized)>=MAX_NODES:break
        by_runtime[str(rid)]=row
        sanitized.append({'runtime_id':rid,'rect':row['rect'],'control_type':row.get('control_type'),
                          'is_enabled':row.get('is_enabled'),'is_offscreen':False,
                          'invoke_supported':row.get('invoke_supported'),
                          'expand_collapse_supported':row.get('expand_collapse_supported')})
    scene=build_scene_graph(app={'hwnd':window['hwnd'],'pid':window['pid'],'process_started':window.get('started'),
                                'process_name':window.get('app')},
                            frame={'coordinate_space':'screen_physical','window_rect':bounds,'registration_id':'situated'},
                            uia=sanitized)
    graph=build_knowledge_graph(scene)
    refs={graph.root.node_id:'window'}
    elements={e.element_id:e for e in scene.elements}
    rows_out=[]
    for node in graph.flatten():
        if node is graph.root:continue
        evidence=elements[node.node_id].evidence[0]
        original=by_runtime.get(evidence.reference,{})
        rid=tuple(original.get('runtime_id') or ())
        ref=selected.get(rid) or 'n'+str(len(rows_out))
        refs[node.node_id]=ref
        rows_out.append({'ref':ref,'kind':node.kind.value,'roles':roles_for(original),
                         'box_relative':relative_box(node.bbox,bounds),
                         'enabled':original.get('is_enabled'),
                         'source':'UIA'})
    relations=[]
    # Geometry is evidence of containment/proximity, not causal connection.
    for rel in sorted(graph.relations,key=lambda r:r.type=='contained_in'):
        if rel.source_id not in refs or rel.target_id not in refs:continue
        a,z=refs[rel.source_id],refs[rel.target_id]
        if a not in controls and z not in controls:continue
        relations.append({'from':a,'to':z,'relation':rel.type,'basis':rel.basis,'causal_verified':False})
        if len(relations)>=MAX_RELATIONS:break
    # Compact representation: candidate nodes, their related context,
    # and aggregate counts of the rest. No raw names or text.
    related={r[k] for r in relations for k in ('from','to')}
    focus=[r for r in rows_out if r['ref'] in controls or r['ref'] in related]
    return {'observation_id':scene.observation_id,'nodes':focus[:64],
            'relations':relations[:48],'counts':graph.kinds(),
            'partial':len(eligible)>MAX_NODES or len(focus)>64 or len(relations)>48,
            'source':'FRESH_UIA_GEOMETRY','action_authorized':False}
