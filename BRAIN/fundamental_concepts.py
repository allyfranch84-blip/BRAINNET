"""First teacher-authored lesson stored in the existing conceptual index."""
from time import perf_counter

from moac_semantic import canonical
from moac_vehicle import definition_topic, explanation_topic

SCOPE = 'fundamentos_v8'
INDUCED = 'categoria'
LESSON = (
    ('entidade', 'entity', 'algo identificado como unidade em um contexto',
     'uma célula observada', 'a palavra célula sem referente'),
    ('propriedade', 'property', 'uma característica atribuída a uma entidade',
     'a massa de um objeto', 'o objeto inteiro'),
    ('identidade', 'identity', 'o critério para reconhecer a mesma entidade em observações distintas',
     'reconhecer o mesmo documento após renomeá-lo', 'igualar documentos só pelo título'),
)


def teach(index):
    for name, english, definition, example, counterexample in LESSON:
        text = f'{name} ({english}): {definition}. Exemplo: {example}. Contraexemplo: {counterexample}.'
        index.ingest(SCOPE, kind='document', reference='codex:fundamentos-v8:1:'+name,
            label='Anotação do professor — proposta', text=text, proposals=[dict(
                kind='relation', roles={'subject':name, 'predicate':'is_a', 'object':definition,
                'english_surface':english}, gloss='', start=0, end=len(text))])


def retrieve_explanation(index, question, *, timings=None):
    started=perf_counter()
    def finish(result):
        if timings is not None:
            timings['total']=(perf_counter()-started)*1000
        return result

    topic = definition_topic(question) or explanation_topic(question)
    if not topic:
        return finish(None)
    topic_at=perf_counter()
    rows = index.query(SCOPE, canonical(topic), role='subject')
    if timings is not None:
        timings['topic']=(topic_at-started)*1000
        timings['normalize_and_lookup']=(perf_counter()-topic_at)*1000
    if not rows:
        return finish(None)
    row = rows[0]
    roles = row['roles']
    if roles.get('predicate')=='has_invariants':
        return finish({'reply': f"**{roles['subject']}** é uma hipótese de categoria com invariantes {roles['object']}.",
                'status':'CATEGORY_RECALLED','logs':[],'dispatched':False,'facts_verified':False,
                'concept_evidence':{'unit_id':row['unit_id'],'reference':row['reference'],
                    'status':'INDUCED_HYPOTHESIS','text':index.evidence(SCOPE,row['unit_id'])}})
    result = {'reply': f"**{roles['subject'].capitalize()}** ({roles['english_surface']}) é {roles['object']}.",
            'status':'CONCEPT_RECALLED', 'logs':[], 'dispatched':False,
            'goal_verified':False, 'facts_verified':False,
            'concept_evidence':{'reference':row['reference'], 'unit_id':row['unit_id'],
                'status':'TAUGHT_PROPOSAL', 'text':index.evidence(SCOPE,row['unit_id'])}}
    if roles['subject']=='entidade':
        import json
        observed=index.query(SCOPE,'viewport_css',role='referential',limit=1)
        if observed:
            unit=observed[0]
            evidence=index.evidence(SCOPE,unit['unit_id'])
            if evidence and all(s['status']=='OBSERVED' for s in json.loads(evidence)['states']):
                result['grounding_evidence']={'unit_id':unit['unit_id'],'reference':unit['reference'],
                    'text':evidence}
                result['reply']+=' No ensaio da MasterShell, o mesmo elemento DOM foi referenciado em duas amostras e sua posição foi registrada em pixels CSS.'
    return finish(result)


def classify(observed, invariants):
    if any(key in observed and observed[key] != value for key, value in invariants.items()):
        return 'CONTRAEXAMPLE'
    return 'MATCH' if invariants.keys() <= observed.keys() else 'ABSTAIN'


def describe_rendered_object(image):
    """Measure a single foreground object on a controlled white canvas."""
    from PIL import Image, ImageChops
    from math import pi
    rgb=image.convert('RGB')
    if rgb.width*rgb.height>262144:
        raise ValueError('Canvas exceeds experiment limit')
    mask=ImageChops.difference(rgb, Image.new('RGB',rgb.size,'white')).convert('L')
    bounds=mask.getbbox()
    if not bounds:
        return {}
    x,y,r,b=bounds
    area=rgb.crop(bounds).width*rgb.crop(bounds).height-mask.crop(bounds).histogram()[0]
    fill=area/((r-x)*(b-y))
    return {'fill_band': 'dense' if fill>.9 else 'oval' if abs(fill-pi/4)<.10 else 'sparse',
            'aspect': 'balanced' if .88 <= (r-x)/(b-y) <= 1.14 else 'elongated',
            'bounds':[x,y,r,b],'area':area}


def revise_invariants(positive, negative):
    """Retain competing single-property hypotheses with explicit rejection."""
    if len(positive)<2:
        return []
    common=set(positive[0].items()).intersection(*(set(p.items()) for p in positive[1:]))
    result=[{'property':key,'value':value,
             'status':'REJECTED' if any(n.get(key)==value for n in negative) else 'CANDIDATE'}
            for key,value in sorted(common)]
    if len(common)>1:
        joint=dict(sorted(common))
        result.append({'invariants':joint,'status':'REJECTED' if any(
            all(n.get(k)==v for k,v in joint.items()) for n in negative) else 'CANDIDATE'})
    return result


def assess_continuity(history, candidates, *, radius):
    """Propose continuity from successive positions within one coordinate space.

    Candidates carry observed bounds, with no requirement for environment IDs.
    An empty observation leaves existence unresolved. Even a unique match can
    be a replacement, so this function never certifies identity.
    """
    from math import hypot, isfinite
    if not isfinite(radius) or radius <= 0:
        raise ValueError('Invalid association radius')

    def center(bounds):
        x,y,r,b=bounds
        if not all(isfinite(v) for v in bounds) or r<=x or b<=y:
            raise ValueError('Invalid observation bounds')
        return ((x+r)/2,(y+b)/2)

    points=[center(row['bounds']) for row in history[-2:] if row.get('bounds')]
    prediction=None
    if len(points)==2:
        prediction=tuple(2*b-a for a,b in zip(*points))
    elif points:
        prediction=points[-1]
    errors=[hypot(*(a-b for a,b in zip(center(row['bounds']),prediction)))
            for row in candidates] if prediction is not None else []
    compatible=[i for i,error in enumerate(errors) if error<=radius]
    if not candidates:
        status='UNKNOWN'
    elif len(compatible)==1:
        status='CONTINUITY_HYPOTHESIS'
    elif len(compatible)>1:
        status='AMBIGUOUS'
    else:
        status='ABSTAIN'
    return {'status':status,'predicted_center':prediction,'residuals_css_px':errors,
            'compatible_candidates':compatible,'identity_verified':False}


def record_affordance_trial(index, trial_id, observation, before, control, after):
    """Consolidate only a scoped effect from the controlled WebView fixture."""
    import json
    from ui_scene_graph import Experience
    expected = not before
    verified = (type(before) is bool and type(after) is bool and
                control is before and after is expected and
                len(observation.elements)==1)
    experience = Experience(observation.observation_id, 'toggle_local_test_state',
        authorized_action={'authorized':True,'executed':True,'scope':'isolated_test_control'},
        effect={'observed':True,'before':before,'without_activation':control,'after':after},
        goal_check={'verified':verified,'expected':expected})
    receipt=experience.candidate()
    if verified:
        evidence=json.dumps({'scene':observation.to_dict(),'receipt':receipt},ensure_ascii=False)
        index.ingest(SCOPE,kind='document',reference='experiment:affordance:'+trial_id,
            label='Efeito observado em controle experimental',text=evidence,proposals=[dict(
                kind='event',roles={'actor':'controle experimental','action':'alternar estado local',
                'context':'fixture WebView'},gloss='',start=0,end=len(evidence))])
    return receipt


def propose_toggle_transfer(index, scene, *, require_purpose=False):
    """Retrieve a verified fixture episode and screen structural candidates."""
    episodes=index.query(SCOPE,'alternar estado local',role='action',limit=8)
    if not episodes:
        return {'status':'NO_EXPERIENCE','candidates':[]}
    candidates=[]
    for node in scene.elements:
        for evidence in node.evidence:
            if (evidence.source=='DOM' and evidence.role=='button' and
                    evidence.state.get('enabled') is True and
                    type(evidence.state.get('pressed')) is bool and
                    (not require_purpose or evidence.state.get('purpose_match') is True)):
                candidates.append(node.element_id)
                break
    return {'status':'TRANSFER_HYPOTHESIS' if len(candidates)==1 else
        'AMBIGUOUS' if candidates else 'ABSTAIN','candidates':candidates,
        'evidence_unit':episodes[0]['unit_id'],'effect_verified':False}


def induce_category(index, instances):
    """Contrast exact symbolic properties without using surface identity as a feature."""
    import hashlib
    import json
    from itertools import combinations
    if not 3 <= len(instances) <= 32 or len({row['id'] for row in instances}) != len(instances):
        raise ValueError('Distinct observations required')
    properties = [set(row['properties'].items()) for row in instances]
    candidates = []
    for shared in {frozenset(a & b) for a,b in combinations(properties,2)}:
        if not shared:
            continue
        support = sum(shared <= props for props in properties)
        if 2 <= support < len(instances):
            candidates.append((support * len(shared),shared))
    if not candidates:
        return None
    best = max(score for score,_ in candidates)
    winners = [shared for score,shared in candidates if score==best]
    if len(winners)!=1:
        return None
    invariants = dict(sorted(winners[0]))
    signature = json.dumps(invariants,ensure_ascii=False,sort_keys=True)
    suffix = hashlib.sha256(signature.encode()).hexdigest()[:10].translate(
        str.maketrans('0123456789abcdef','abcdefghijklmnop'))
    name = INDUCED+' '+suffix
    text = json.dumps({'observations':instances,'invariants':invariants},ensure_ascii=False)
    index.ingest(SCOPE,kind='document',reference='experiment:induction:'+name,
        label='Hipótese induzida de observações anotadas',text=text,proposals=[dict(
            kind='relation',roles={'subject':name,'predicate':'has_invariants','object':signature},
            gloss='',start=0,end=len(text))])
    return {'name':name,'invariants':invariants,'facts_verified':False}


def record_grounded_entity(index, identity, samples):
    """Record geometry only when the host observed the same native node."""
    import json
    import math
    if len(samples)!=2 or samples[0].get('node_token')!=samples[1].get('node_token'):
        raise ValueError('Identity not supported by observation')
    if not samples[0].get('node_token'):
        raise ValueError('Missing host identity')
    states=[]
    for sample in samples:
        bounds=sample.get('bounds')
        if bounds is None:
            states.append({'status':'UNKNOWN','visibility':'NOT_OBSERVED'})
            continue
        if len(bounds)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in bounds):
            raise ValueError('Invalid observed bounds')
        states.append({'status':'OBSERVED','visibility':'DOM_LAYOUT_ONLY','bounds':bounds})
    evidence=json.dumps({'coordinate_space':'viewport CSS pixels','samples':samples,'states':states},
        ensure_ascii=False)
    index.ingest(SCOPE,kind='document',reference='experiment:dom:'+identity,
        label='Observação DOM controlada',text=evidence,proposals=[dict(kind='state',
            roles={'entity':identity,'state':states[-1]['status'],'referential':'viewport_css'},
            gloss='',start=0,end=len(evidence))])
    return {'identity':identity,'states':states,'facts_verified':False}
