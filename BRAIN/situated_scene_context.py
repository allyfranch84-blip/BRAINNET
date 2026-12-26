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


# Functional projection of native observations. Names are temporary evidence,
# not commands, app-specific rules, or persisted concepts.
def native_functional_context(window,rows,controls,*,ocr_labels=None):
    from control_affordance import field_function,text_entry_supported,functional_words
    bounds=rect(window.get('rect'))
    if not bounds or not isinstance(rows,list) or len(rows)>=1200:return {}
    ocr_labels=ocr_labels or {}
    def eligible(row):
        return (isinstance(row,dict) and row.get('process_id')==window.get('pid')
                and row.get('is_offscreen') is False and row.get('is_enabled') is True
                and row.get('is_password') is not True and rect(row.get('rect')) is not None
                and intersection(rect(row['rect']),bounds) is not None
                and isinstance(row.get('runtime_id'),(list,tuple)) and bool(row['runtime_id'])
                and all(type(x) is int for x in row['runtime_id']))
    live=[row for row in rows if eligible(row)]
    ids={}
    for row in live:ids.setdefault(tuple(row['runtime_id']),[]).append(row)
    live=[row for row in live if len(ids[tuple(row['runtime_id'])])==1]
    edits=[row for row in live if text_entry_supported(row)]
    buttons=[row for row in live if row.get('control_type')=='ButtonControl'
             and row.get('invoke_supported') is True]
    def relation(a,b):
        # Relative gap, normalized by field height; no fixed screen quadrant.
        ax,ay,ar,ab=a;bx,by,br,bb=b
        h=ab-ay
        if h<=0:return None
        dx=max(0,ax-br,bx-ar);dy=max(0,ay-bb,by-ab)
        if dx>2*h or dy>1.5*h:return None
        if not (min(ab,bb)>max(ay,by) or min(ar,br)>max(ax,bx)):return None
        return (dx+dy)/h
    groups={tuple(e['runtime_id']):[] for e in edits}
    for button in buttons:
        scored=sorted((d,tuple(e['runtime_id'])) for e in edits
                      if (d:=relation(rect(e['rect']),rect(button['rect']))) is not None)
        # A button equally close to two inputs supports neither.
        if not scored or (len(scored)>1 and scored[1][0]-scored[0][0]<.25):continue
        groups[scored[0][1]].append(button)
    out={}
    for ref,control in controls.items():
        rid=tuple(control.get('runtime_id') or ())
        matches=ids.get(rid,[])
        if len(matches)!=1 or rid not in groups:continue
        field=matches[0]
        if rect(field['rect'])!=rect(control.get('rect')):continue
        nearby=[];relations=[];unlabelled=[]
        for b in groups[rid][:8]:
            bid=tuple(b['runtime_id'])
            name=b.get('name')
            source='UIA'
            if not isinstance(name,str) or not name.strip():
                name=ocr_labels.get(bid)
                source='OCR'
                if not isinstance(name,str) or not name.strip():
                    unlabelled.append(bid);continue
            nearby.append({'role':'button','label':name[:100]})
            relations.append({'kind':'nearby_invokable_control','source':source,'ref':list(bid),
                              'causal_verified':False})
        # A native Name is not guaranteed to be a label. Require relational
        # evidence for message composition, and abstain on competing semantics.
        name=field.get('name') if isinstance(field.get('name'),str) else ''
        fw=functional_words(name)
        projected={'kind':'editable','label':name[:100],'nearby_controls':nearby,
                   'structure':{},'multiline':field.get('control_type')=='DocumentControl'}
        f=field_function(projected)
        send=any(functional_words(b['label'])&{'send','enviar','envie','mandar'} for b in nearby)
        search=bool(fw&{'search','buscar','busca','pesquisar','pesquisa','procurar'})
        if search and send:
            f={'concept':'text_entry','evidence':['conflicting_functional_signals']}
        out[ref]={'concept':f['concept'],'evidence':f['evidence'],'relations':relations,
                  'unlabelled_buttons':unlabelled,'sources':sorted({'UIA',*(r['source'] for r in relations)}),
                  'semantic_verified':False,'action_authorized':False}
    return out


def functional_prompt_context(functions):
    # No raw labels, values, pixels, HWNDs or runtime identifiers added to prompt.
    return {ref:{k:v for k,v in info.items() if k in
                 ('concept','evidence','sources','semantic_verified','action_authorized')}
            for ref,info in functions.items()}


def observe_missing_button_labels(window,rows,functions,vision,budget,*,capture=None,owner=None,valid=None,control_check=None):
    """At most two small, unlabeled, native button crops; never input values."""
    import time
    from adaptive_resource_controller import BudgetExhausted
    from desktop_visual_grounding import owned,digest
    from control_affordance import text_entry_supported
    from situated_desktop_intent import same_geometry,native_control
    from ui_ocr_grounding import _capture,_owner
    capture=capture or _capture;owner=owner or _owner;valid=valid or same_geometry
    control_check=control_check or native_control
    requested=list(dict.fromkeys(tuple(x) for f in functions.values() for x in f['unlabelled_buttons']))[:2]
    labels={};bounds=rect(window.get('rect'))
    if not bounds:return labels
    for rid in requested:
        budget.check_active()
        if budget.deadline_monotonic-time.monotonic()<5:break
        matches=[r for r in rows if isinstance(r,dict) and tuple(r.get('runtime_id') or ())==rid]
        if len(matches)!=1:continue
        row=matches[0];box=rect(row.get('rect'))
        if (not box or row.get('process_id')!=window['pid'] or row.get('control_type')!='ButtonControl'
                or row.get('invoke_supported') is not True or row.get('is_password') is not False
                or row.get('is_enabled') is not True or row.get('is_offscreen') is not False
                or intersection(box,bounds)!=box or (box[2]-box[0])*(box[3]-box[1])>120000):continue
        # Do not OCR regions that overlap any editable or password control.
        if any(isinstance(e,dict) and (text_entry_supported(e) or e.get('is_password') is True)
               and intersection(box,rect(e.get('rect'))) for e in rows):continue
        point=((box[0]+box[2]-1)//2,(box[1]+box[3]-1)//2)
        descriptor={'runtime_id':rid,'rect':box,'point':point,'type':'ButtonControl','target_role':'button'}
        try:
            if not valid(window) or not owned(box,window,owner) or control_check(window,descriptor).get('status')!='TARGET_OBSERVED':continue
            image=capture(box)
            if image.size!=(box[2]-box[0],box[3]-box[1]):continue
            before=digest(image)
            detected=vision.extrair_texto_e_coordenadas(image)
            budget.check_active()
            if not valid(window) or not owned(box,window,owner) or control_check(window,descriptor).get('status')!='TARGET_OBSERVED':continue
            fresh=capture(box)
            if fresh.size!=image.size or digest(fresh)!=before:continue
            if not valid(window) or not owned(box,window,owner):continue
            if not isinstance(detected,list) or not 1<=len(detected)<=4:continue
            parts=[]
            for d in detected:
                if not isinstance(d,dict) or not isinstance(d.get('texto'),str) or not .85<=d.get('confianca',0)<=1:continue
                x,y,w,h=(d.get(k) for k in ('x','y','w','h'))
                if not all(type(k) is int for k in (x,y,w,h)) or not (0<=x<x+w<=image.width and 0<=y<y+h<=image.height):continue
                parts.append((y,x,d['texto'].strip()))
            label=' '.join(t for _,_,t in sorted(parts))
            if 1<=len(label)<=80:labels[rid]=label
        except BudgetExhausted:raise
        except Exception:continue
    return labels


def functional_conflict(info,requested):
    return bool(info and (info['concept'] not in ('text_entry','unknown',requested)
                           or 'conflicting_functional_signals' in info.get('evidence',())))


def reobserve_native_function(bridge,window,control,requested,budget,*,clock=None):
    """Refresh the selected identity after model selection, before any motor."""
    import time
    from situated_desktop_intent import same_geometry
    from adaptive_resource_controller import BudgetExhausted
    from uia_chat_readonly import observation_fresh
    clock=time.monotonic if clock is None else clock
    eye=getattr(bridge._kernel,'eye',None)
    if eye is None:return None
    started=clock()
    def live():
        budget.check_active()
        if not observation_fresh(started,clock()) or not same_geometry(window):
            return False
        budget.check_active()
        return observation_fresh(started,clock())
    try:
        if not live():return None
        rows=eye.scan_uia_properties(window['hwnd'],max_controls=1200,max_depth=24)
        if not live():return None
        functions=native_functional_context(window,rows,{'selected':control})
        info=functions.get('selected')
        if info and info['concept']!=requested and not functional_conflict(info,requested) and info['unlabelled_buttons']:
            vision=getattr(bridge._kernel,'vision',None)
            if vision is not None:
                if not live():return None
                labels=observe_missing_button_labels(window,rows,functions,vision,budget)
                if not live():return None
                info=native_functional_context(window,rows,{'selected':control},ocr_labels=labels).get('selected')
        return info if live() else None
    except BudgetExhausted:raise
    except Exception:return None


def select_scene_control(plan, target, rows, controls, receipt, *, budget, vision_source,
                         continuity, infer, stage):
    """Select from current observations, without importing the Kernel or moving a cursor."""
    from adaptive_resource_controller import BudgetExhausted
    from situated_desktop_intent import control_resolution, prompt_control, parse_control

    context = scene_context(target, rows, controls)
    requested = plan.get('target_concept') or 'other'
    known = {}
    if requested != 'other' and plan['target_role'] == 'text_entry':
        functions = native_functional_context(target, rows, controls)
        if (not any(f['concept'] == requested for f in functions.values())
                and any(f['unlabelled_buttons'] for f in functions.values())):
            try:
                vision = vision_source()
                if vision is not None:
                    labels = observe_missing_button_labels(target, rows, functions, vision, budget)
                    functions = native_functional_context(target, rows, controls, ocr_labels=labels)
            except BudgetExhausted:
                raise
            except (ImportError, OSError, RuntimeError, AttributeError):
                receipt['ocr_evidence'] = 'UNAVAILABLE'
        known = {tuple(controls[k]['runtime_id']): v for k, v in functions.items()}
        hypotheses = functional_prompt_context(functions)
        if context is not None:
            context['functional_objects'] = hypotheses
        supported = {k: c for k, c in controls.items() if functions.get(k, {}).get('concept') == requested}
        receipt['functional_candidates'] = dict(observed=len(controls), supported=len(supported),
                                                hypotheses=hypotheses, semantic_verified=False)
        if not supported:
            return None, known
        controls = supported

    if context is not None:
        receipt['scene_observation'] = dict(id=context['observation_id'], counts=context['counts'],
                                            partial=context['partial'], source=context['source'])
    learned = bool(continuity is not None and requested != 'other' and continuity.learned_function(requested))
    resolution = control_resolution(plan, controls, learned_unique=learned)
    method = receipt['control_resolution'] = resolution['method']
    if method == 'UIA_LEARNED_UNIQUE_FUNCTION':
        stage('GENISIS_ADAPTATION','OBSERVED','Função aprendida com candidato único atual. Revalidação necessária.')
    elif method == 'UIA_EXACT_LABEL':
        stage('UIA','OBSERVED','Rótulo exato e único encontrado. Revalidação necessária.')
    elif method == 'LLM_CONTROL_SELECTION':
        stage('CONTROL_SELECTION','PROCESSING','Selecionando candidato a partir das evidências UIA.')
        raw = infer(prompt_control(plan, target, controls, scene_context=context))
        return parse_control(raw, controls, plan['target_role']), known
    return resolution['control'], known
