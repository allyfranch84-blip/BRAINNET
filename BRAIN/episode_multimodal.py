"""Bounded views of an already scoped H-MEM episode. No new observations or writes."""
from base64 import b64encode
from copy import deepcopy
from io import BytesIO

_MODALITIES = frozenset(('text', 'audio', 'visual', 'structural', 'motor', 'simulation'))


def _scene_valid(scene):
    if not isinstance(scene, dict) or scene.get('format') != 'moac-contours-1' or scene.get('source') != 'controlled_rgb':
        return False
    size, parts, relations = (scene.get(k) for k in ('size', 'parts', 'relations'))
    if not isinstance(size, list) or len(size) != 2 or any(type(n) is not int or n <= 0 for n in size) or size[0]*size[1] > 262144:
        return False
    w, h = size
    if not isinstance(parts, list) or len(parts) > 32 or not isinstance(relations, list) or len(relations) > 5*32*32:
        return False
    ids, vertices = set(), 0
    for p in parts:
        if not isinstance(p, dict) or type(p.get('id')) is not int or p['id'] in ids:
            return False
        ids.add(p['id'])
        rgb, contours = p.get('rgb'), p.get('contours')
        if not isinstance(rgb, list) or len(rgb) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in rgb):
            return False
        if not isinstance(contours, list) or not 1 <= len(contours) <= 2048:
            return False
        for contour in contours:
            if not isinstance(contour, list) or not contour:
                return False
            vertices += len(contour)
            if vertices > 2048:
                return False
            for point in contour:
                if not isinstance(point, list) or len(point) != 2 or any(type(v) is not int for v in point) or not (0 <= point[0] < w and 0 <= point[1] < h):
                    return False
    return all(isinstance(r, list) and len(r) == 3 and type(r[0]) is int and type(r[2]) is int and r[0] in ids and r[2] in ids and isinstance(r[1], str) and r[1] in ('contém em projeção','contato 2D','separação 2D','à esquerda de','acima de') for r in relations)


class _PinnedEpisode:
    """Adapter to the existing visual codec: it may read this exact copy only."""
    def __init__(self, node):
        self.node = deepcopy(node)

    def get_episodic_node(self, node_id):
        return deepcopy(self.node) if node_id == self.node['node_id'] else None


def _visual(node):
    if node.get('context') != 'moac-contours-1':
        return {'status':'UNAVAILABLE'}
    if not _scene_valid(node.get('payload')):
        return {'status':'INVALID_STORED_SCENE'}
    try:
        from moac_visual_codec import recall_scene
        image, receipt = recall_scene(_PinnedEpisode(node), node['node_id'], node['session_id'])
        if receipt.get('consistent') is not True:
            return {'status':'INCONSISTENT_RECONSTRUCTION'}
        if image.size != tuple(node['payload']['size']):
            return {'status':'INCONSISTENT_RECONSTRUCTION'}
        buf = BytesIO()
        image.save(buf, format='PNG')
        raw = buf.getvalue()
        if len(raw) > 1048576:
            return {'status':'OUTPUT_LIMIT'}
        return {'status':'RECONSTRUCTED_CONSISTENT', 'source':'controlled_rgb',
                'format':'image/png', 'size':list(image.size), 'png_base64':b64encode(raw).decode('ascii'),
                'consistent_with_stored_descriptors':True, 'original_pixels_verified':False,
                'facts_verified':False}
    except Exception:
        return {'status':'UNAVAILABLE'}


def assemble_views(node, rows, *, scope, episode_id, render_visual=False):
    """Use the already selected exact episode, not similarity as identity.

    Excerpts and relations remain stored proposals. Modality is provenance of
    a proposal, not proof that raw sensory content or factual evidence exists.
    """
    if node.get('node_id') != episode_id or node.get('session_id') != scope:
        raise ValueError('EPISODE_SCOPE_MISMATCH')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 31:
        raise ValueError('EPISODE_EVIDENCE_LIMIT')
    evidence, polarities = [], {}
    for row in rows:
        roles = row['roles']
        if row['scope'] != scope or row['reference'] != 'episode:'+episode_id or roles['episode'] != episode_id:
            raise ValueError('EVIDENCE_SCOPE_MISMATCH')
        modality = roles.get('modality')
        if not isinstance(modality, str) or modality not in _MODALITIES:
            modality = 'unknown'
        evidence.append({'unit_id':row['unit_id'], 'source_id':row['source_id'],
                         'modality':modality, 'evidence_ref':roles.get('evidence_ref'),
                         'status':'STORED_PROPOSAL', 'facts_verified':False})
        key = tuple(roles.get(k) for k in ('subject','predicate','object'))
        polarity = roles.get('polarity')
        if all(isinstance(k,str) and k for k in key) and polarity in ('positive','negative'):
            polarities.setdefault(key,set()).add(polarity)
    conflicts = sum(len(v)>1 for v in polarities.values())
    visual = _visual(node) if render_visual else {'status':'NOT_REQUESTED'}
    return {'schema':'waves.episode_views.v1', 'evidence':evidence,
            'semantic':{'status':'STORED_EXCERPTS', 'count':len(rows)},
            'conceptual':{'status':'CONFLICTING_PROPOSALS' if conflicts else 'STORED_PROPOSALS', 'conflicts':conflicts},
            'visual':visual, 'audio':{'status':'NOT_RECONSTRUCTED', 'proposal_references':sum(e['modality']=='audio' for e in evidence)},
            'identity_verified':False, 'facts_verified':False, 'execution_authorized':False}
