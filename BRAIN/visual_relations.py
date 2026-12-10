"""Bounded relational drafts compiled to the existing scene renderer.
The exact graph is a model proposal, never observational or factual evidence.
"""
import re

MAX_NODES = 12
MAX_RELATIONS = 8
LABEL_LIMIT = 22


def _label(value, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in value)):
        raise ValueError('INVALID_RELATION_LABEL')
    return value.strip()


def _ident(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,32}', value):
        raise ValueError('INVALID_RELATION_ID')
    return value


def _items(value, lo, hi):
    if not isinstance(value, list) or not lo <= len(value) <= hi:
        raise ValueError('INVALID_RELATION_COUNT')
    return value


def _fields(row, expected):
    if not isinstance(row, dict) or set(row) != set(expected):
        raise ValueError('INVALID_RELATION_FIELDS')


def compile_relation_map(draft):
    """Validate exact directed triples; render one readable row per relation.

    Repeated node labels refer to the same graph ID. No topology is invented.
    Coordinates are deterministic, independent of LLM and external libraries.
    """
    _fields(draft, ('type', 'title', 'nodes', 'relations'))
    if draft['type'] != 'relation_map':
        raise ValueError('INVALID_RELATION_TYPE')
    title = _label(draft['title'], 100)
    nodes, labels = {}, set()
    for row in _items(draft['nodes'], 2, MAX_NODES):
        _fields(row, ('id', 'label'))
        ident = _ident(row['id'])
        label = _label(row['label'], LABEL_LIMIT)
        if ident in nodes or label.casefold() in labels:
            raise ValueError('DUPLICATE_RELATION_NODE')
        nodes[ident] = label
        labels.add(label.casefold())
    edges, seen, used, shapes = [], set(), set(), []
    for i, row in enumerate(_items(draft['relations'], 1, MAX_RELATIONS)):
        _fields(row, ('subject', 'predicate', 'object'))
        a, b = _ident(row['subject']), _ident(row['object'])
        predicate = _label(row['predicate'], LABEL_LIMIT)
        key = (a, predicate.casefold(), b)
        if a not in nodes or b not in nodes or a == b or key in seen:
            raise ValueError('INVALID_RELATION_EDGE')
        seen.add(key)
        used.update((a, b))
        y = 55 + i * 82
        shapes.extend([
            ['rect', 16, y-25, 328, 50, 'blue'],
            ['rect', 656, y-25, 328, 50, 'teal'],
            ['text', 180, y, nodes[a], 'ink', 14],
            ['text', 500, y-14, predicate, 'ink', 14],
            ['arrow', 350, y+10, 650, y+10, 'gray'],
            ['text', 820, y, nodes[b], 'ink', 14],
        ])
        edges.append({'subject': a, 'predicate': predicate, 'object': b,
                      'status': 'UNVERIFIED', 'render_row': i})
    if used != set(nodes):
        raise ValueError('UNRENDERED_RELATION_NODE')
    scene = {'version': 1, 'type': 'scene', 'title': title, 'shapes': shapes}
    graph = {'version': 1, 'kind': 'relation_map', 'title': title,
             'nodes': [{'id': k, 'label': v} for k, v in nodes.items()],
             'edges': edges, 'provenance': 'MODEL_GENERATED',
             'conceptual_fidelity_verified': False, 'facts_verified': False}
    return scene, graph


def relation_text(graph):
    """Textual equivalent of the same directed graph; no inference."""
    labels = {n['id']: n['label'] for n in graph['nodes']}
    return '\n'.join(labels[e['subject']] + ' — ' + e['predicate'] + ' → ' +
                     labels[e['object']] for e in graph['edges'])


def relation_schema():
    def string(n):
        return {'type': 'string', 'minLength': 1, 'maxLength': n}
    def obj(p):
        return {'type': 'object', 'properties': p, 'required': list(p),
                'additionalProperties': False}
    def array(item, lo, hi):
        return {'type': 'array', 'items': item, 'minItems': lo, 'maxItems': hi}
    return obj({'type': {'type': 'string', 'enum': ['relation_map']},
                'title': string(100),
                'nodes': array(obj({'id': string(32), 'label': string(LABEL_LIMIT)}), 2, MAX_NODES),
                'relations': array(obj({'subject': string(32), 'predicate': string(LABEL_LIMIT),
                                        'object': string(32)}), 1, MAX_RELATIONS)})


RELATION_PROMPT = ('Use relation_map para relações conceituais nomeadas e direcionadas. '
    'Campos: type, title, nodes (id, label), relations (subject, predicate, object). '
    'IDs ASCII de até 32 caracteres; rótulos únicos e predicados de até 22 caracteres. '
    '2 a 12 nós, 1 a 8 relações; todos os nós devem participar. '
    'Preserve a direção de cada relação, não confunda analogia com identidade ou causalidade. '
    'O compilador gera linhas de leitura; não informe coordenadas. '
    'São proposições do modelo, não fatos verificados. ')
