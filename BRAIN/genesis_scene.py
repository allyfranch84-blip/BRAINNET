"""Current-session scene candidates, derived from authorized peripheral samples.

No capture, persistence, identity assertion, action or external I/O. The caller
owns cadence, scope and cancellation. Exact candidate rows remain authoritative.
"""
from copy import deepcopy
from time import monotonic
import math

def _box(box):
    return (isinstance(box,(list,tuple)) and len(box)==4 and
            all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1 for x in box)
            and box[0]<box[2] and box[1]<box[3])

def _iou(a,b):
    intersection=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return intersection/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-intersection)

def _center(box):
    return ((box[0]+box[2])/2,(box[1]+box[3])/2)

def associate(previous,current,*,max_distance=.12):
    """Unique same-kind proximity/overlap only; crossing candidates stay ambiguous."""
    edges={}
    for i,a in enumerate(previous):
        for j,b in enumerate(current):
            if a['kind']!=b['kind'] or a['source']!=b['source']:continue
            d=math.dist(_center(a['box']),_center(b['box']))
            aw,ah=a['box'][2]-a['box'][0],a['box'][3]-a['box'][1]
            bw,bh=b['box'][2]-b['box'][0],b['box'][3]-b['box'][1]
            if _iou(a['box'],b['box'])>=.3 or (d<=max_distance and .65<=bw/aw<=1.5 and .65<=bh/ah<=1.5):
                edges[i,j]=d
    return {j:i for i,j in edges if sum(p==i for p,q in edges)==1 and sum(q==j for p,q in edges)==1}

def spatial_pairs(rows):
    """Single source of unique geometry/object overlap evidence."""
    edges=[(a,b) for a in rows for b in rows
           if a['source']=='CPU_GEOMETRY' and b['source']=='YOLOX'
           and _iou(a['box'],b['box'])>=.5]
    return [(a,b) for a,b in edges
            if sum(x is a for x,y in edges)==1
            and sum(y is b for x,y in edges)==1]


class SceneAccumulator:
    def __init__(self,engine=None):
        self.engine=engine
        self.previous=[]
        self.vector=None
        self.at=None
        self.next_id=1
        self.receipt=None

    def update(self,summary,detector,at):
        rows=[]
        for row in summary.get('shape_candidates',[])[:16]:
            if row.get('kind') in ('square','rectangle','triangle','round') and _box(row.get('box')):
                rows.append({'source':'CPU_GEOMETRY','kind':row['kind'],'box':list(row['box'])})
        for row in detector.get('candidates',[])[:12]:
            if detector.get('status')=='CANDIDATES' and isinstance(row.get('label'),str) and len(row['label'])<=40 and _box(row.get('box')):
                candidate={'source':'YOLOX','kind':row['label'],'box':list(row['box'])}
                score=row.get('score')
                if type(score) in (int,float) and math.isfinite(score) and 0<=score<=1:
                    candidate['score']=float(score)
                rows.append(candidate)
        recent=self.at is not None and 0<at-self.at<=6
        previous=self.previous if recent else []
        matches=associate(previous,rows)
        for j,row in enumerate(rows):
            if j in matches:
                before=previous[matches[j]]
                row['track']=before['track']
                row['displacement']=round(math.dist(_center(row['box']),_center(before['box'])),4)
                row['samples']=min(before['samples']+1,1000000)
            else:
                row['track']=self.next_id
                self.next_id+=1
                row['samples']=1
        # Spatial corroboration is a hypothesis, not a verified identity.
        # Reject ambiguous overlaps rather than merging unrelated candidates.
        relations=[{'geometry_track':a['track'],'object_track':b['track'],
                    'shape':a['kind'],'label':b['kind'],
                    'overlap':round(_iou(a['box'],b['box']),4),
                    'score':b.get('score')}
                   for a,b in spatial_pairs(rows)]
        removed=len(previous)-len(matches)
        similarity=None;vector_bytes=0
        vector=None
        if self.engine is not None and rows:
            from visual_geometry import encode_observed_candidates
            try:
                vector=encode_observed_candidates(rows,self.engine)
                vector_bytes=int(vector.nbytes)
                if recent and self.vector is not None:
                    similarity=round(max(-1.,min(1.,self.engine.similarity(self.vector,vector))),5)
            except (ValueError,TypeError,AttributeError,RuntimeError):vector=None
        self.vector=vector
        self.at=at
        self.previous=rows
        self.receipt={'status':'CANDIDATES' if rows else 'EMPTY_SAMPLE','observed_at':at,
            'candidates':rows,'spatial_relations':relations,'tracked':len(matches),'new_candidates':len(rows)-len(matches),
            'unassociated_previous':removed,'comparison_available':recent,
            'detector_status':detector.get('status','DISABLED'),'detector_calls':detector.get('model_calls',0),
            'detector_model':detector.get('model'), 'detector_reason':detector.get('reason'),
            'detector_processing_ms':detector.get('processing_ms'),
            'edge_density':summary.get('edge_density'),'radial_power':summary.get('radial_power'),
            'fhrr_bytes':vector_bytes,'fhrr_similarity':similarity,
            'identity_verified':False,'semantic_verified':False,'action_authorized':False,'memory_written':False}
        return deepcopy(self.receipt)

def current_scene(kernel,*,number=None,clock=monotonic):
    """Planner-facing read of same-monitor fresh evidence; no implicit capture."""
    from foveal_readout import monitor_rect
    manager=getattr(kernel,'visual_attention',None)
    worker=getattr(manager,'_continuous_vision',None)
    if worker is None or getattr(manager,'allow_capture',None) is not True:
        return {'status':'UNAVAILABLE','action_authorized':False}
    state=worker.snapshot()
    monitor=state.get('monitor')
    if number is not None and number!=monitor:return {'status':'SCOPE_MISMATCH','action_authorized':False}
    if state.get('status')!='SAMPLING':return {'status':state.get('status','UNAVAILABLE'),'action_authorized':False}
    present=getattr(kernel,'perceptual_present',None)
    rect=monitor_rect(present.snapshot(),monitor) if present is not None and type(monitor) is int else None
    if rect is None or tuple(rect)!=tuple(state.get('rect',())):return {'status':'CONTEXT_CHANGED','action_authorized':False}
    stamp=state.get('observed_at')
    now=clock()
    if type(stamp) not in (float,int) or not 0<=now-stamp<=4:
        return {'status':'STALE','action_authorized':False}
    scene=state.get('scene')
    if not isinstance(scene,dict) or not 0<=now-scene['observed_at']<=6:scene=None
    # If pixels changed after analysis, the old candidate scene is not current.
    if scene and state.get('last_change_at',0)>scene['observed_at']:scene=None
    return {'status':'OBSERVED_SAMPLE','monitor':monitor,'frames':state['frames'],
        'changed_samples':state['changed_samples'],'last_change_at':state.get('last_change_at'),
        'last_change_bbox':state.get('last_change_bbox'),'age_ms':round((now-stamp)*1000),
        'scene':scene,'analysis_status':state.get('analysis_status','NOT_RUN'),'action_authorized':False,'semantic_verified':False}

def planner_hint(kernel, *, concept_scope=None, concept_recall=None,
                 scope_allowed=None, check_active=None, context_authorized=False):
    try:r=current_scene(kernel)
    except (ValueError,TypeError,AttributeError,RuntimeError):r={'status':'UNAVAILABLE','action_authorized':False}
    scene=r.get('scene') or {}
    # Existing shared WAVES receipts are useful even if no scene is current.
    # They describe completed host observations, never a live sensor grant.
    temporal_hint={'status':'UNAVAILABLE','action_authorized':False}
    try:
        temporal=getattr(getattr(getattr(kernel,'vsa',None),'wave_monitor',None),'temporal',None)
        if temporal is not None:
            temporal_hint=temporal.perceptual_hint()
    except (ValueError,TypeError,AttributeError,RuntimeError):
        pass
    # Only an explicitly authorized host task may request conceptual recall.
    # Ordinary peripheral/planner reads remain free of memory I/O.
    concepts=[]
    if (context_authorized is True and callable(concept_recall)
            and callable(scope_allowed) and callable(check_active)
            and r.get('status')=='OBSERVED_SAMPLE'):
        from perceptual_concept_bridge import recall_revalidated_object
        monitor=r.get('monitor')
        rows=[a for a in scene.get('candidates',[]) if a.get('source')=='YOLOX']
        for row in rows[:2]:
            receipt=recall_revalidated_object(track=row.get('track'),
                scope=concept_scope, recall=concept_recall,
                read_scene=lambda: current_scene(kernel,number=monitor),
                check_active=check_active,scope_allowed=scope_allowed,
                context_authorized=True,limit=4)
            if receipt.get('context_rechecked'):
                concepts.append(receipt)
        # Discard the entire batch if its original scene is no longer current.
        try:
            latest=current_scene(kernel,number=monitor)
            if (latest.get('status')!='OBSERVED_SAMPLE'
                    or latest.get('scene')!=scene
                    or check_active() is not True
                    or scope_allowed(concept_scope) is not True):
                concepts=[]
        except Exception:
            concepts=[]
    return {'status':r['status'],'monitor':r.get('monitor'),'age_ms':r.get('age_ms'),
        'conceptual_receipts':concepts,
        'changed_samples':r.get('changed_samples'),'last_change_bbox':r.get('last_change_bbox'),
        'scene_status':scene.get('status',r.get('analysis_status','REQUIRES_OBSERVATION')),
        'scene_current':bool(scene),
        'candidate_count':len(scene.get('candidates',[])),
        'spatial_relations':scene.get('spatial_relations',[]),
        'tracked_candidates':scene.get('tracked',0),'detector_status':scene.get('detector_status','UNKNOWN'),
        'temporal_receipts':temporal_hint,
        'requires_fresh_grounding':True,'action_authorized':False}

def render_scene(r,*,changes=False):
    if r['status']!='OBSERVED_SAMPLE':
        return 'GÊNESE: não há amostra contínua atual confirmada ('+r['status']+'). Nenhuma conclusão sobre a tela.'
    lines=['GÊNESE — DISPLAY'+str(r['monitor'])+', amostra de '+str(r['age_ms'])+' ms atrás.',
           str(r['frames'])+' amostras; '+str(r['changed_samples'])+' apresentaram diferenças na grade reduzida.']
    box=r.get('last_change_bbox')
    if box:lines.append('Última região de diferença (grade 160 × 90): '+str(box)+'.')
    scene=r.get('scene')
    if not scene:
        lines.append('Cena atual não confirmada ('+r.get('analysis_status','NOT_RUN')+'); é necessária nova análise focal.')
    else:
        labels={'square':'quadrado','rectangle':'retângulo','triangle':'triângulo','round':'forma arredondada'}
        if not changes:
            lines.append('Candidatos atuais: '+(', '.join(labels.get(a['kind'],a['kind'])+' #'+str(a['track']) for a in scene['candidates']) or 'nenhum')+'.')
        if not changes:
            for relation in scene.get('spatial_relations',[]):
                lines.append('Hipótese espacial: '+labels.get(relation['shape'],relation['shape'])+
                             ' / '+relation['label']+'; IoU '+str(relation['overlap'])+
                             '; escore do detector '+str(relation['score'])+'.')
        lines.append('Associações temporais candidatas: '+str(scene['tracked'])+'; novos candidatos: '+str(scene['new_candidates'])+'; anteriores sem associação: '+str(scene['unassociated_previous'])+'.')
        lines.append('Detector: '+scene['detector_status']+'; representação FHRR: '+str(scene['fhrr_bytes'])+' bytes.')
        if scene.get('detector_model'):lines.append('Modelo visual: '+str(scene['detector_model'])+'.')
        if scene.get('detector_status')=='DISABLED':lines.append('Detector sem modelo ONNX configurado (BRAINNET_VISUAL_YOLOX_ONNX e SHA256).')
        if scene.get('detector_reason'):lines.append('Diagnóstico do detector: '+str(scene['detector_reason'])+'.')
        if scene.get('detector_processing_ms') is not None:lines.append('Inferência do detector: '+str(scene['detector_processing_ms'])+' ms.')
    lines.append('Diferença de pixels e associação espacial não confirmam identidade, função ou significado. Sem atuação.')
    return '\n'.join(lines)
