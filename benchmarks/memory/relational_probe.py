"""MEM-001: bounded experiment, not a runtime route or a fact verifier."""
from itertools import permutations
from time import perf_counter
import json

SCOPE = 'memory_relational_lab'
LESSON = (
    ('conceito:relação', 'describes', 'ligação tipada entre entidades'),
    ('conceito:abstração', 'preserves', 'estrutura relevante entre exemplos'),
    ('conceito:analogia', 'compares', 'estruturas relacionais de domínios distintos'),
    ('conceito:categoria', 'groups_by', 'invariantes e critérios de inclusão'),
    ('conceito:hipótese', 'requires', 'evidência independente para validação'),
    ('relação:is_a', 'relation_kind', 'classificação'),
    ('relação:part_of', 'relation_kind', 'composição'),
    ('relação:part_of', 'distinct_from', 'relação:is_a'),
    ('relação:causes', 'distinct_from', 'relação:correlates_with'),
    ('conceito:polissemia', 'requires', 'identidade de sentido contextual'),
)


def teach(index):
    """Explicit teacher proposals in existing H-MEM index; no automatic promotion."""
    text = '\n'.join(' | '.join(row) for row in LESSON)
    units = []
    start = 0
    for subject, predicate, obj in LESSON:
        end = start + len(' | '.join((subject, predicate, obj)))
        units.append(dict(kind='relation', roles=dict(subject=subject, predicate=predicate,
                          object=obj, epistemic='teacher_proposal'), gloss='', start=start, end=end))
        start = end + 1
    return index.ingest(SCOPE, kind='document', reference='chat4:mem001:metaconcepts:v1',
                        label='Chat 4 — propostas conceituais MEM-001', text=text, proposals=units)


def signature(nodes, edges):
    """Canonical small directed typed graph; identities are ignored, types are not."""
    if not 1 <= len(nodes) <= 6 or len(edges) > 24:
        raise ValueError('GRAPH_BUDGET')
    if any(a not in nodes or b not in nodes or not p for a, p, b in edges):
        raise ValueError('INVALID_EDGE')
    if len(set(edges)) != len(edges):
        raise ValueError('DUPLICATE_EDGE')
    best = None
    for order in permutations(nodes):
        ids = {node: i for i, node in enumerate(order)}
        candidate = (tuple(nodes[node] for node in order),
                     tuple(sorted((ids[a], p, ids[b]) for a, p, b in edges)))
        if best is None or candidate < best:
            best = candidate
    return best


def propose(left, right):
    """Structure is a candidate for analogy, never proof of identity or function."""
    if not left['source'] or not right['source'] or left['source'] == right['source']:
        raise ValueError('DISTINCT_EVIDENCE_REQUIRED')
    match = signature(left['nodes'], left['edges']) == signature(right['nodes'], right['edges'])
    return dict(status='ANALOGY_CANDIDATE' if match else 'ABSTAIN',
                sources=[left['source'], right['source']], facts_verified=False,
                identity_verified=False, execution_authorized=False)


def example(source, names, *, reverse=False, predicate='changes_access', kind='barrier'):
    a, b, c = names
    return dict(source=source, nodes={a: 'operation', b: kind, c: 'target'},
                edges=[(a, 'acts_on', b), (c, predicate, b) if reverse else (b, predicate, c)])


def run():
    train = example('fixture:door', ('open', 'door', 'room'))
    cases = [
        (example('fixture:valve', ('turn', 'valve', 'fluid')), True),
        (example('fixture:permission', ('grant', 'permission', 'resource')), True),
        (example('fixture:gate', ('lift', 'gate', 'passage')), True),
        (example('fixture:reverse', ('open', 'door', 'room'), reverse=True), False),
        (example('fixture:correlation', ('open', 'door', 'room'), predicate='correlates_with'), False),
        (example('fixture:mind', ('open', 'mind', 'idea'), kind='belief'), False),
    ]
    elapsed = []
    for target, expected in cases:
        started = perf_counter()
        result = propose(train, target)
        elapsed.append((perf_counter() - started) * 1000)
        assert (result['status'] == 'ANALOGY_CANDIDATE') == expected
        assert not any(result[k] for k in ('facts_verified', 'identity_verified', 'execution_authorized'))
        assert result['sources'] == [train['source'], target['source']]
    try:
        propose(train, train)
    except ValueError:
        pass
    else:
        raise AssertionError('duplicate evidence accepted')
    try:
        signature({str(i): 'x' for i in range(7)}, [])
    except ValueError:
        pass
    else:
        raise AssertionError('budget exceeded')
    print(json.dumps(dict(cases=len(cases), positive=3, negative=3, extra_guards=2,
                          proposed_lesson_relations=len(LESSON), max_ms=max(elapsed))))


if __name__ == '__main__':
    run()
