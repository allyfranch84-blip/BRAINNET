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


def scene_properties(scene):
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
    properties = scene_properties(scene)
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
