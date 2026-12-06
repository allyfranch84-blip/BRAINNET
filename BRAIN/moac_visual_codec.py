"""Experimental descriptor codec. Exact data remains in the scene receipt."""
import time

from hyperdimensional import FHRRHyperdimensionalEngine
from ghrr_core import GHRRHyperdimensionalEngine


def visual_intent(text):
    """Controlled vocabulary for experimental composition in the WebView."""
    import re
    colors={'azul':'#2050c0','verde':'#239050','vermelho':'#c02020'}
    shapes={'círculo':'ellipse','quadrado':'rect'}
    match=re.fullmatch(r'produza um (círculo|quadrado) (azul|verde|vermelho)[.]?',
                       text.strip().casefold())
    if not match:
        return None
    shape,color=match.groups()
    return shapes[shape],18,18,colors[color],32


def measure_codec(descriptors):
    """Compare descriptor retrieval at several sizes, using explicit labels."""
    vocabulary = {'aspect': ('balanced','elongated'),
                  'fill_band': ('dense','oval','sparse')}
    result=[]
    for dimension in (256, 1024, 10000):
        engine=FHRRHyperdimensionalEngine(dimension=dimension)
        roles={key:engine.text_to_hypervector('role:'+key) for key in vocabulary}
        values={value:engine.text_to_hypervector('value:'+value)
                for choices in vocabulary.values() for value in choices}
        fpe_base=engine.text_to_hypervector('viewport-x')
        errors=0
        started=time.perf_counter()
        encoded=[]
        for row in descriptors:
            terms=[engine.bind(roles[key],values[row[key]]) for key in vocabulary]
            x,y,right,bottom=row['bounds']
            phase=engine.fractional_bind(fpe_base,(x+right)/192)
            encoded.append(engine.bundle([*terms,phase]))
        encoding_s=time.perf_counter()-started
        started=time.perf_counter()
        for row,vector in zip(descriptors,encoded):
            for key,choices in vocabulary.items():
                approx=engine.unbind(vector,roles[key])
                recovered=max(choices,key=lambda value:engine.similarity(approx,values[value]))
                errors+=recovered!=row[key]
        retrieval_s=time.perf_counter()-started
        # Compare equal payload bytes, rather than identical nominal dimensions.
        ordered=GHRRHyperdimensionalEngine(dim=dimension//2)
        a=ordered.generate_vector('translate')
        b=ordered.generate_vector('scale')
        ab=ordered.bind(a,b)
        ba=ordered.bind(b,a)
        result.append(dict(dimension=dimension,fhrr_bytes=encoded[0].nbytes,
            ghrr_bytes=ab.nbytes,encoding_s=encoding_s,retrieval_s=retrieval_s,
            decoded_fields=len(descriptors)*len(vocabulary),errors=errors,
            reversed_order_similarity=ordered.similarity(ab,ba)))
    return result

def observe_scene(image):
    """Bounded flat-colour experiment. Components are regions, not object identities."""
    import cv2
    import numpy as np
    from PIL import Image
    from fundamental_concepts import describe_rendered_object
    from semantic_concepts import concept_id

    if not 0 < image.width * image.height <= 262144:
        raise ValueError('canvas limit')
    rgb = image.convert('RGB')
    palette = rgb.getcolors(17)
    if palette is None or not any(c == (255, 255, 255) for _, c in palette):
        raise ValueError('unsupported palette or background')
    pixels = np.asarray(rgb)
    parts, masks, edges = [], [], []
    vertices = 0
    for _, color in sorted(palette):
        if color == (255, 255, 255):
            continue
        mask = cv2.inRange(pixels, color, color)
        count, labels = cv2.connectedComponents(mask, connectivity=8)
        if len(parts) + count - 1 > 32:
            raise ValueError('region limit')
        for n in range(1, count):
            component = (labels == n).astype('uint8')
            contours, _ = cv2.findContours(component, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
            vertices += sum(len(c) for c in contours)
            if vertices > 2048:
                raise ValueError('contour limit')
            features = describe_rendered_object(Image.fromarray(255 - component * 255))
            parts.append(dict(id=len(parts), concept=concept_id('entidade'),
                              rgb=list(color), contours=[c.reshape(-1, 2).tolist() for c in contours],
                              **features))
            masks.append(component)

    for i, mask in enumerate(masks):
        adjacent = cv2.dilate(mask, np.ones((3, 3), 'uint8'))
        # Empty space disconnected from the padded exterior is enclosed in 2D.
        outside = np.pad(mask, 1)
        cv2.floodFill(outside, None, (0, 0), 2)
        for j, other in enumerate(masks):
            if i == j:
                continue
            if np.all(outside[1:-1, 1:-1][other > 0] == 0):
                edges.append([i, 'contém em projeção', j])
            if i < j:
                touching = cv2.countNonZero(adjacent & other)
                edges.append([i, 'contato 2D' if touching else 'separação 2D', j])
            x, y, right, bottom = parts[i]['bounds']
            if right <= parts[j]['bounds'][0]:
                edges.append([i, 'à esquerda de', j])
            if bottom <= parts[j]['bounds'][1]:
                edges.append([i, 'acima de', j])
    return dict(format='moac-contours-1', size=list(rgb.size), parts=parts, relations=edges,
                source='controlled_rgb', function='ABSTAIN', depth=None, identity='SCENE_LOCAL')


def predicate_summary(scene):
    """Order-independent predicates for contrastive induction, not functional labels."""
    return {predicate: True for _, predicate, _ in scene['relations']}


def remember_scene(memory, image, session, step):
    """Use the supplied experimental H-MEM only. Never retain the input raster."""
    from pathlib import Path
    import json
    from fundamental_concepts import SCOPE, classify
    if Path(memory.db_path).name != 'hmem_test.db':
        raise ValueError('experimental H-MEM required')
    scene = observe_scene(image)
    scene['hypotheses'] = []
    properties = predicate_summary(scene)
    # Predicates are deliberately not indexed. Look up the same sorted signatures
    # that induce_category stores. At most five distinct spatial predicates here.
    from itertools import combinations
    for size in range(1, len(properties) + 1):
        for keys in combinations(sorted(properties), size):
            signature = json.dumps(dict.fromkeys(keys, True), ensure_ascii=False, sort_keys=True)
            for row in memory.conceptual_index.query(SCOPE, signature, role='object'):
                roles = row['roles']
                if (roles.get('predicate') == 'has_invariants' and
                        row['reference'] == 'experiment:induction:' + roles['subject'] and
                        roles['object'] == signature and
                        classify(properties, json.loads(signature)) == 'MATCH'):
                    scene['hypotheses'].append(dict(unit_id=row['unit_id'], name=roles['subject'],
                                                    status='INDUCED_HYPOTHESIS', facts_verified=False))
    scene['anchors'] = {}
    for name in ('entidade', 'propriedade', 'identidade'):
        rows = memory.conceptual_index.query(SCOPE, name, role='subject')
        scene['anchors'][name] = [r['unit_id'] for r in rows if
                                  r['reference'] == 'codex:fundamentos-v8:1:' + name]
    return memory.record_episodic_node('entidade', scene, 'moac-contours-1', session, step)


def recall_scene(memory, node_id, session):
    """Reconstruct exclusively from the exact episode, with independent re-observation."""
    import cv2
    import numpy as np
    from PIL import Image
    node = memory.get_episodic_node(node_id)
    if not node or node['session_id'] != session or node['context'] != 'moac-contours-1':
        raise ValueError('unknown experiment')
    scene = node['payload']
    w, h = scene['size']
    if scene['format'] != node['context'] or min(w, h) <= 0 or w*h > 262144:
        raise ValueError('invalid scene')
    canvas = np.full((h, w, 3), 255, dtype=np.uint8)
    lines = []
    for part in scene['parts']:
        contours = [np.asarray(c, dtype=np.int32) for c in part['contours']]
        cv2.drawContours(canvas, contours, -1, tuple(part['rgb']), cv2.FILLED)
        lines.append(f"Região {part['id']} RGB {part['rgb']} em {part['bounds']}")
    lines.extend(f'{a} {relation} {b}' for a, relation, b in scene['relations'])
    reconstructed = Image.fromarray(canvas)
    observed = observe_scene(reconstructed)
    matches = all(observed[key] == scene[key] for key in ('parts', 'relations'))
    return reconstructed, dict(description='. '.join(lines), graph=scene, consistent=matches)

def scene_properties(scene):
    """Keep incidence and evidence. Scene-local IDs never imply persistence."""
    return {'nodes': {str(p['id']): {k: v for k, v in p.items() if k != 'contours'}
                      for p in scene['parts']},
            'edges': [dict(subject=str(a), predicate=r, object=str(b), evidence=i)
                      for i, (a, r, b) in enumerate(scene['relations'])]}


def match_structure(pattern, target, *, budget=5000):
    """FHRR ranks candidates. Only an injective symbolic embedding is evidence."""
    from collections import Counter
    vsa = FHRRHyperdimensionalEngine(dimension=256)

    def index(graph):
        roles = {n: Counter() for n in graph['nodes']}
        edges = set()
        for edge in graph['edges']:
            a, r, b = edge['subject'], edge['predicate'], edge['object']
            edges.add((a, r, b))
            if r in ('contato 2D', 'separação 2D'):
                edges.add((b, r, a))
        for a, r, b in edges:
            roles[a]['out:'+r] += 1
            roles[b]['in:'+r] += 1
        return roles, edges

    left, required = index(pattern)
    right, available = index(target)
    if not required:
        return None
    def vector(counts):
        return vsa.bundle([vsa.generate_vector(s) for s in counts.elements()])

    choices = {}
    for a, roles in left.items():
        candidates = [b for b in right if roles <= right[b] and
                      pattern['nodes'][a]['concept'] == target['nodes'][b]['concept']]
        if roles:
            key = vector(roles)
            candidates.sort(key=lambda b: -vsa.similarity(key, vector(right[b])))
        choices[a] = candidates
    order = sorted(left, key=lambda a: len(choices[a]))
    mapping = {}

    def search():
        nonlocal budget
        if len(mapping) == len(order):
            return mapping.copy()
        a = order[len(mapping)]
        for b in choices[a]:
            if budget <= 0:
                return None
            budget -= 1
            if b in mapping.values():
                continue
            mapping[a] = b
            if all((mapping[x], r, mapping[y]) in available for x, r, y in required
                   if x in mapping and y in mapping):
                found = search()
                if found:
                    return found
            del mapping[a]
        return None
    return search()


def simplify_canvas(image):
    """Lossy attention input only. Assume light, low-chroma background at the border."""
    import cv2
    import numpy as np
    from PIL import Image
    if not 0 < image.width * image.height <= 262144:
        raise ValueError('canvas limit')
    rgb = np.asarray(image.convert('RGB'))
    border = np.concatenate((rgb[0], rgb[-1], rgb[:,0], rgb[:,-1]))
    background = np.median(border, axis=0)
    if min(background) < 180 or np.ptp(background) > 30:
        raise ValueError('background unknown')
    smooth = cv2.medianBlur(rgb, 3)
    fg = np.linalg.norm(smooth-background, axis=2) > 58
    count, labels = cv2.connectedComponents(fg.astype('uint8'))
    if count > 17:
        raise ValueError('fragmented foreground')
    reduced = np.full_like(rgb, 255)
    for i in range(1, count):
        region = labels == i
        reduced[region] = np.median(smooth[region], axis=0)
    return Image.fromarray(reduced)


def temporal_observation(images, *, incomplete=()):
    """White-space connectivity is an observation in projection only."""
    import cv2
    import numpy as np
    from fundamental_concepts import assess_continuity
    states, tracks = [], []
    previous, histories = [], {}
    for t, image in enumerate(images):
        scene = observe_scene(image)
        if states and scene['size'] != states[0]['size']:
            raise ValueError('coordinate frame changed')
        white = np.all(np.asarray(image.convert('RGB')) == 255, axis=2)
        _, labels = cv2.connectedComponents(white.astype('uint8'), connectivity=4)
        passage = bool((set(labels[:, 0]) & set(labels[:, -1])) - {0})
        graph = scene_properties(scene)
        states.append(dict(size=scene['size'], graph=graph,
                           passage=None if t in incomplete else passage))
        links = []
        for p in previous:
            candidates = [q for q in scene['parts'] if q['rgb'] == p['rgb']]
            match = assess_continuity(histories.get(p['id'], []) + [p], candidates,
                                      radius=max(scene['size']) / 3)
            ids = [candidates[i]['id'] for i in match['compatible_candidates']]
            event = 'UNKNOWN'
            if t in incomplete or t-1 in incomplete:
                event = 'OCCLUSION_POSSIBLE'
            elif len(ids) > 1:
                event = 'AMBIGUOUS'
            elif ids:
                q = candidates[match['compatible_candidates'][0]]
                event = ('TRANSFORMATION' if p['area'] != q['area'] else
                         'DISPLACEMENT' if p['bounds'] != q['bounds'] else 'STABLE')
            else:
                event = 'DISAPPEARANCE_OR_REPLACEMENT'
            links.append(dict(source=p['id'], candidates=ids, event=event, verified=False))
        histories = {}
        for link, source in zip(links, previous):
            if len(link['candidates']) == 1:
                target = link['candidates'][0]
                if sum(target in other['candidates'] for other in links) > 1:
                    link['event'] = 'AMBIGUOUS'
                elif link['event'] != 'OCCLUSION_POSSIBLE':
                    histories[target] = [source]
        if previous:
            tracks.append(links)
        previous = scene['parts']
    if len(states) < 2:
        raise ValueError('sequence required')
    path = [s['passage'] for s in states]
    return dict(states=states, tracks=tracks, causal=False,
                opening=None if None in path else any(not a and b for a,b in zip(path,path[1:])))


def teach_transition(memory, observation, session, step):
    """Store observed projection changes as evidence, never as a causal skill."""
    from pathlib import Path
    if Path(memory.db_path).name != 'hmem_test.db' or observation['opening'] is None:
        raise ValueError('complete experimental episode required')
    return memory.record_episodic_node('transformação', observation, 'p62-transition', session, step)


def transfer_transition(memory, examples, session, observation):
    """Conservative analogy across keyframes. No assertion of shared physical identity."""
    states = observation['states']
    path = [s['passage'] for s in states]
    if None in path:
        return None
    evidence = []
    for key in dict.fromkeys(examples):
        node = memory.get_episodic_node(key)
        if not node or node['session_id'] != session or node['context'] != 'p62-transition':
            continue
        prior = node['payload']['states']
        if [s['passage'] for s in prior] != path:
            continue
        if all(match_structure(a['graph'], b['graph']) for a,b in zip(prior, states)):
            evidence.append(key)
    if not evidence:
        return None
    return dict(status='ANALOGY_HYPOTHESIS', evidence=evidence, causal=False,
                observed_transition=path, facts_verified=False)


def abstract_drawing(graph, size, scale=1):
    """Imagined bounding primitives, without access to episode contours."""
    from PIL import Image, ImageDraw
    if not 0 < scale <= 4 or min(size) <= 0 or max(size)*scale > 2048:
        raise ValueError('invalid drawing dimensions')
    image = Image.new('RGB', tuple(round(v*scale) for v in size), 'white')
    draw = ImageDraw.Draw(image)
    parents = {e['subject'] for e in graph['edges'] if e['predicate']=='contém em projeção'}
    for i, part in graph['nodes'].items():
        x,y,r,b = (round(v*scale) for v in part['bounds'])
        paint = draw.ellipse if part['fill_band']=='oval' else draw.rectangle
        paint((x,y,r-1,b-1), **{'outline' if i in parents else 'fill':tuple(part['rgb'])})
    return image


def observed_layout_graph(layout):
    """Project validated DOM layout into a transient, content-free spatial graph.
    Geometry is observed, semantic role is structural, pixel appearance unknown.
    No page text, values, URL, screenshots, model or persistence.
    """
    from math import isfinite
    w,h=layout['viewport']
    if not all(type(v) in (int,float) and isfinite(v) and 24<=v<=8192 for v in (w,h)):
        raise ValueError('viewport')
    parts=[]
    sources=(('controls',40),('visual_regions',12),('text',32))
    total=sum(len(layout.get(k,[])) for k,_ in sources)
    for channel,limit in sources:
        count=0
        for row in layout.get(channel,[]):
            if len(parts)>=63 or count>=limit:break
            if channel=='controls' and row.get('center_hit') is not True:continue
            a,b,c,d=row['rect']
            if not all(type(v) in (int,float) and isfinite(v) for v in (a,b,c,d)) or not 0<=a<c<=w+.1 or not 0<=b<d<=h+.1:continue
            role=row.get('role') if channel=='controls' else 'visual_region' if channel=='visual_regions' else 'text_region'
            if role not in ('button','link','textbox','searchbox','combobox','tab','menuitem','checkbox','radio','slider','visual_region','text_region'):continue
            box=[a,b,min(w,c),min(h,d)]
            if box[2]<=a or box[3]<=b:continue
            if any(p['role']==role and p['bounds']==box for p in parts):continue
            parts.append({'id':len(parts)+1,'role':role,'bounds':box,'evidence':'DOM_LAYOUT'})
            count+=1
    return {'format':'observed-layout-1','size':[w,h],'parts':parts,'truncated':layout.get('truncated') is True or total>len(parts),
            'source':'DOM_LAYOUT','pixels_observed':False,'function_verified':False}


def render_observed_layout(graph):
    """Use the existing declarative scene ABI, with uniform scale and role colors."""
    from visual_scene import validate_scene,W,H
    if graph.get('format')!='observed-layout-1' or not graph.get('parts'):raise ValueError('empty layout')
    w,h=graph['size']
    scale=min((W-20)/w,(H-20)/h)
    ox=(W-w*scale)/2;oy=(H-h*scale)/2
    shapes=[]
    ordered=sorted(graph['parts'],key=lambda p:0 if p['role']=='visual_region' else 1 if p['role']=='text_region' else 2)
    for part in ordered:
        a,b,c,d=part['bounds'];x=ox+a*scale;y=oy+b*scale
        width=(c-a)*scale;height=(d-b)*scale
        if min(width,height)<1:continue
        role=part['role']
        color='gray' if role=='text_region' else 'orange' if role=='visual_region' else 'teal' if role in ('textbox','searchbox') else 'blue'
        shapes.append(['rect',x,y,width,height,color])
    return validate_scene({'version':1,'type':'scene','title':'Estrutura observada do navegador','shapes':shapes})
