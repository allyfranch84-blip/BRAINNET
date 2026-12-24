"""Read-only world model of an interface: type, objects, affordances, possible actions.

Does not click, type, focus, or persist Kernel state. Explicit HWND/PID only.
"""
from __future__ import annotations

from pathlib import Path
import json
import time

from attention_anchor import AttentionRegistry
from ui_interface_learning import learn_from_world
from ui_knowledge_graph import annotate_category_relations, build_knowledge_graph
from ui_scene_graph import build_scene_graph
from ui_semantic_memory import recall_instance
from ui_site_profile import load_profiles
from ui_vision_classifier import classify_graph
from uia_chat_readonly import scan_explicit_window, task_active, window_binding, observation_fresh


def _ocr_names(ocr) -> tuple:
    names = []
    for row in ocr or ():
        name = row.get('name') if isinstance(row, dict) else None
        if name:
            names.append(str(name))
    return tuple(names)


def functional_context(scene,image=None,graph=None):
    """Combine only registered regions. Neighbour labels never leave the interpreter."""
    from control_affordance import function_candidates
    from ui_ontology import ICON_HINTS
    rect=scene.frame.get('window_rect')
    eligible=[e for e in scene.elements if e.bbox and any(
        v.coordinate_space=='screen_physical' and v.state.get('offscreen') is not True for v in e.evidence)]
    from ui_scene_graph import spatial_labels,field_labels,overlap
    graph=graph or build_knowledge_graph(scene)
    parent={c.node_id:n.node_id for n in graph.flatten() for c in n.children}
    controls=[(e.element_id,e.bbox) for e in eligible if e.role in ('button','menuitem','hyperlink','textbox')]
    words=[(v.bbox,v.name) for e in eligible for v in e.evidence if v.source=='OCR'
           and v.coordinate_space=='screen_physical' and (v.confidence is None or v.confidence>=.65)]
    labels=spatial_labels(controls,words)
    fields=[(e.element_id,e.bbox) for e in eligible if e.role=='textbox']
    captions=[(e.element_id,v.bbox,v.name) for e in eligible for v in e.evidence
              if v.source=='OCR' and v.bbox and v.coordinate_space=='screen_physical'
              and v.confidence is not None and v.confidence>=.8]
    external=field_labels(fields,captions,controls,parent)
    for key,_ in fields:labels.pop(key,None)
    labels.update(external)
    result=[]
    crops=0
    eligible.sort(key=lambda e:e.role not in ('button','menuitem','hyperlink','textbox'))
    for e in eligible[:256]:
        symbol=next((v.state.get('symbol') or v.name for v in e.evidence
                     if v.source=='VISION' and (v.state.get('symbol') or v.name) in ICON_HINTS),None)
        if not symbol and e.role not in ('button','textbox','hyperlink','menuitem'):continue
        l,t,r,b=e.bbox
        if not symbol and image is not None and rect and crops<16 and e.role=='button':
            crops+=1
            from visual_shape_candidates import symbol_candidates
            if rect[0]<=l<r<=rect[2] and rect[1]<=t<b<=rect[3]:
                sx,sy=image.width/(rect[2]-rect[0]),image.height/(rect[3]-rect[1])
                roi=image.crop((int((l-rect[0])*sx),int((t-rect[1])*sy),
                                int((r-rect[0])*sx),int((b-rect[1])*sy)))
                icons=symbol_candidates(roi) if min(roi.size)>=6 else []
                if len(icons)==1:symbol=icons[0]['kind']
        names=[a.name for a in e.evidence if a.source in ('UIA','DOM') and a.name]
        label=labels.get(e.element_id,'')
        native=function_candidates(e.role,names[0]) if names else ()
        read=function_candidates(e.role,label) if label else ()
        base=native if names else read
        functions=base
        # Only ambiguous symbols and option menus consume neighbouring words.
        if symbol or 'options' in base:
            adjacent=[]
            if symbol in ('pontos_h','pontos_v','lupa','zoom') or 'options' in base:
                for other in eligible[:512]:
                    if other is e or not other.name or other.role not in ('text','textbox','label','unknown','button'):continue
                    x,y,u,v=other.bbox
                    if v<=t or b<=y or parent.get(other.element_id)!=parent.get(e.element_id):continue
                    if all(a.source=='OCR' and a.confidence is not None and a.confidence<.65 for a in other.evidence):continue
                    gap=max(0,l-u,x-r)
                    if gap<=max(100,3*(b-t)):adjacent.append((gap,other.name))
            nearby=[name for _,name in sorted(adjacent)[:8]]
            top=bool(rect and t<rect[1]+.15*(rect[3]-rect[1]))
            functions=function_candidates(e.role,names[0] if names else label,symbol,nearby,top=top)
        conflict=bool(names and read and read[0] not in native)
        functions=tuple(dict.fromkeys((*functions,*read)))
        if not functions:continue
        ambiguous=any(key!=e.element_id and overlap(e.bbox,box)>=.7 for key,box in controls)
        grounded=functions[0] in (*native,*read)
        if symbol and base:
            visual=function_candidates(e.role,'',symbol,nearby,top=top)
            if visual and base[0] not in visual:conflict=True
            if symbol=='zoom' and base[0]=='search':conflict=True
        if functions[0]=='send':
            import re
            def message_label(value):
                return bool(re.fullmatch(r'(enviar|send)( (uma |a )?(mensagem|message))?',
                                         ' '.join(value.casefold().split())))
            grounded=bool(names or label) and all(message_label(v) for v in [*names,label] if v)
        if e.role=='textbox' and any(a.state.get('focusable') is False for a in e.evidence):
            grounded=False
        result.append(dict(element_id=e.element_id,hypotheses=functions,role=e.role,
                           symbol=symbol,container=parent.get(e.element_id),ocr_associated=bool(label),
                           conflict=conflict,ambiguous=ambiguous,grounded=grounded,action_authorized=False))
    return result


def interpret_ui_world(*, app, frame, uia=(), dom=(), ocr=(), visual=(), profiles=None,
                       memory_dir=None, learn_dir=None, spatial_memory=None, image=None) -> dict:
    scene = build_scene_graph(app=app, frame=frame, uia=uia, dom=dom, ocr=ocr, visual=visual)
    spatial_updates = spatial_memory.remember_scene(scene) if spatial_memory is not None else 0
    graph = build_knowledge_graph(scene)
    classification = classify_graph(graph, profiles=profiles or load_profiles(), ocr_tokens=_ocr_names(ocr))
    annotate_category_relations(graph, classification.get('category'))
    registry = AttentionRegistry()
    hwnd, pid = app.get('hwnd'), app.get('pid')
    registry.attach(hwnd=hwnd, pid=pid, element_id=graph.root.node_id, tracked_object='Window',
                    bbox=graph.root.bbox, observation_id=scene.observation_id, state={'role': 'window'})
    for node in graph.flatten():
        if node is graph.root:
            continue
        if node.kind.value in ('Textbox', 'Button', 'Document', 'Tree', 'Timeline', 'VideoPlayer'):
            registry.attach(hwnd=hwnd, pid=pid, element_id=node.node_id, tracked_object=node.kind.value,
                            bbox=node.bbox, observation_id=scene.observation_id,
                            state={'role': node.role, **node.object_state})
    remembered = None
    if memory_dir and classification.get('instance') and classification['instance'] != 'UNKNOWN':
        remembered = recall_instance(Path(memory_dir), classification['instance'])
    learned = None
    if learn_dir is not None:
        learned = learn_from_world(
            {'status': classification.get('status'), 'category': classification.get('category'),
             'instance': classification.get('instance'), 'generalized': classification.get('generalized'),
             'match_score': classification.get('match_score'), 'support': classification.get('support'),
             'workflow': classification.get('workflow'), 'possible_actions': classification.get('possible_actions'),
             'important_elements': classification.get('important_elements'), 'kinds': classification.get('kinds')},
            Path(learn_dir))
    tree = graph.to_dict(include_names=False)
    anchors = [a.to_dict() for a in registry.all()]
    return {
        'status': classification.get('status', 'INCONCLUSIVE'),
        'observation_id': scene.observation_id,
        'category': classification.get('category'),
        'instance': classification.get('instance'),
        'generalized': classification.get('generalized', False),
        'evidence_status': classification.get('evidence_status'),
        'match_score': classification.get('match_score'),
        'support': classification.get('support'),
        'probability': None,
        'important_elements': classification.get('important_elements') or [],
        'possible_actions': classification.get('possible_actions') or [],
        'workflow': classification.get('workflow') or [],
        'kinds': classification.get('kinds') or graph.kinds(),
        'graph': tree,
        'functional_context':functional_context(scene,image,graph),
        'relations': tree.get('relations') or [],
        'physical_cursor': registry.physical.to_dict(),
        'attention_anchors': anchors,
        'virtual_cursors': anchors,
        'remembered': remembered,
        'learned': learned,
        'spatial_memory_updates': spatial_updates,
        'action_authorized': False,
        'execution_authorized': False,
        'reason': classification.get('reason'),
    }


def world_chat_reply(result: dict) -> str:
    status = result.get('status')
    if status != 'OBSERVED':
        return (f"UI WORLD {status}: HWND {result.get('hwnd')}, PID {result.get('pid')}; "
                f"{result.get('reason') or 'sem categoria estrutural'}. "
                f"Nenhuma ação autorizada.")
    kinds = ', '.join(f"{k} ({n})" for k, n in sorted((result.get('kinds') or {}).items()))
    elements = ', '.join(sorted({e.get('kind') for e in result.get('important_elements') or [] if e.get('kind')}))
    actions = ', '.join(result.get('possible_actions') or []) or 'nenhuma comprovada'
    instance = result.get('instance') or 'UNKNOWN'
    generalized = ' generalizado' if result.get('generalized') else ''
    support = result.get('support')
    support_txt = f'; suporte estrutural {support}' if support is not None else ''
    learned = result.get('learned') or {}
    learn_txt = f"; aprendizagem {learned.get('status')}" if learned.get('status') else ''
    return (f"UI WORLD OBSERVED: HWND {result.get('hwnd')}, PID {result.get('pid')}; "
            f"categoria {result.get('category')} ({instance}{generalized}){support_txt}; "
            f"elementos {elements or 'não destacados'}; tipos {kinds}; "
            f"ações possíveis (não autorizadas): {actions}; "
            f"{len(result.get('attention_anchors') or result.get('virtual_cursors') or [])} âncoras de atenção; "
            f"cursor físico único não movido. Somente leitura{learn_txt}.")


def observe_explicit_window_world(hwnd, pid, *, scanner, provider_available, inspector=None,
                                  process_name=None, ocr=(), visual=(), profiles=None,
                                  memory_dir=None, learn_dir=None, clock=time.perf_counter, image=None):
    from adaptive_resource_controller import current_task_budget
    from uia_chat_readonly import inspect_window
    budget = current_task_budget.get()
    started = clock()
    inspect = inspector if inspector is not None else inspect_window
    scan = scan_explicit_window(hwnd, pid, scanner=scanner, provider_available=provider_available,
                                inspector=inspect, keep_rows=True, clock=clock)
    rows = scan.pop('rows', None)
    binding = scan.pop('_window_binding', None)
    result = {**scan, 'action_authorized': False, 'execution_authorized': False}
    if scan.get('status') != 'OBSERVED' or not isinstance(rows, list):
        result['reply'] = world_chat_reply({**result, 'status': scan.get('status'),
                                            'reason': scan.get('reason')})
        return result
    def rejected(status):
        out={'status':status,'hwnd':hwnd,'pid':pid,'action_authorized':False,
             'execution_authorized':False,'reason':'Observação desatualizada ou tarefa interrompida'}
        return {**out,'reply':world_chat_reply(out)}
    def live():
        if not task_active(budget):return 'UNAVAILABLE'
        if not observation_fresh(started,clock()):return 'OBSERVATION_EXPIRED'
        try:
            if binding is None or window_binding(inspect(hwnd))!=binding:return 'CONTEXT_CHANGED'
        except Exception:
            return 'CONTEXT_CHANGED'
        if not task_active(budget):return 'UNAVAILABLE'
        return None if observation_fresh(started,clock()) else 'OBSERVATION_EXPIRED'
    stale = live()
    if stale is not None:return rejected(stale)
    world = interpret_ui_world(
        app={'hwnd': hwnd, 'pid': pid, 'process_name': process_name,
             'process_started':binding['started']},
        frame={'coordinate_space': 'screen_physical', 'window_rect': binding['rect'],
               'registration_id': 'explicit'},
        uia=rows, ocr=ocr, visual=visual, profiles=profiles, memory_dir=memory_dir,
        learn_dir=None, image=image,
    )
    stale = live()
    if stale is not None:return rejected(stale)
    # Only the explicit opt-in path writes a provisional profile. Reject
    # stale interpretations before calling the existing learning consumer.
    if learn_dir is not None:
        world['learned'] = learn_from_world(world, Path(learn_dir))
        stale = live()
        if stale is not None:return rejected(stale)
    merged = {**result, **world, 'hwnd': hwnd, 'pid': pid, 'control_count': scan.get('control_count'),
              'types': scan.get('types'), 'elapsed_ms': scan.get('elapsed_ms')}
    merged['reply'] = world_chat_reply(merged)
    return merged


def load_fixture(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def track_key(role,runtime,aid,name):
    import hashlib
    tag=hashlib.blake2s(repr((aid,' '.join(name.split()))).encode(),digest_size=12).digest()
    return role,tuple(runtime),tag


def track_controls(window,display,rows,image,previous,memory,scope):
    """Frame-local UIA tracks. Keep closed labels and fingerprints, never text or pixels."""
    from collections import Counter
    from control_affordance import function_candidates
    from PIL import Image
    roles={'ButtonControl':'button','EditControl':'textbox','MenuItemControl':'menuitem',
           'HyperlinkControl':'hyperlink','PaneControl':'pane','ToolBarControl':'toolbar',
           'DocumentControl':'document','MenuControl':'menu'}
    entries=[]
    left,top=display['left'],display['top']
    width,height=display['width'],display['height']
    for row in rows:
        role=roles.get(row.get('control_type'))
        if (not role or row.get('process_id')!=window[1] or row.get('is_password') is not False
                or row.get('is_offscreen') is not False or not row.get('runtime_id')):continue
        box=row.get('rect')
        if not box or len(box)!=4:continue
        l,t,r,b=box
        if not (left<=l<r<=left+width and top<=t<b<=top+height):continue
        entries.append((role,tuple(row['runtime_id']),tuple(box),row))
    counts=Counter(entry[1] for entry in entries)
    tracks={}
    crops=0
    for role,runtime,box,row in entries:
        if counts[runtime]!=1:continue
        name=str(row.get('name') or '')
        key=track_key(role,runtime,row.get('automation_id'),name)
        native=function_candidates(role,name) if role in ('button','textbox','menuitem','hyperlink') else ()
        effect=None
        fingerprint=None
        if image is not None and role=='button' and crops<24:
            crops+=1
            l,t,r,b=box
            coords=(int((l-left)*image.width/width),int((t-top)*image.height/height),
                    int((r-left)*image.width/width),int((b-top)*image.height/height))
            if coords[2]>coords[0] and coords[3]>coords[1]:
                crop=image.crop(coords)
                gray=crop.resize((8,8),Image.Resampling.BOX).convert('L').tobytes()
                mean=sum(gray)//64
                fingerprint=(mean,sum(1<<i for i,pixel in enumerate(gray) if pixel>mean))
                if memory is not None:
                    effect=memory.ui_forecast(scope,crop)
        old=previous.get(key)
        changed=bool(old and fingerprint and old['signature'] and
                     (abs(fingerprint[0]-old['signature'][0])>18 or
                      (fingerprint[1]^old['signature'][1]).bit_count()>12))
        tracks[key]=dict(box=box,functions=native,enabled=row.get('is_enabled') is True,
                         effect=effect,signature=fingerprint,appearance_changed=changed,
                         moved=bool(old and old['box']!=box),new=not old)
    return tracks
