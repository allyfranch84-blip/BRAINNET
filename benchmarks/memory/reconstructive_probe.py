"""MEM-002 experiment: connect existing episode, concept index and visual codec.
No operational writes, inference, raw audio, or automatic factual promotion.
"""
import hashlib
import json
from pathlib import Path


def _digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _episode(memory, session, episode_id):
    if Path(memory.db_path).name != 'hmem_test.db':
        raise ValueError('EXPERIMENTAL_HMEM_REQUIRED')
    if not isinstance(session, str) or not session.strip() or len(session) > 128:
        raise ValueError('INVALID_SESSION')
    node = memory.get_episodic_node(episode_id)
    if not node or node['session_id'] != session or node['node_id'] != episode_id:
        raise ValueError('EPISODE_UNAVAILABLE')
    return node


def remember(memory, session, episode_id, statements):
    """Store host-supplied (Proposal, semantic excerpt) pairs as proposals."""
    from abstract_understanding import Proposal
    _episode(memory, session, episode_id)
    if not 1 <= len(statements) <= 32:
        raise ValueError('STATEMENT_BUDGET')
    lines, roles = [], []
    for proposal, excerpt in statements:
        if not isinstance(proposal, Proposal) or proposal.relation.scope != session:
            raise ValueError('INVALID_PROPOSAL_SCOPE')
        if not isinstance(excerpt, str) or not excerpt.strip() or len(excerpt) > 256:
            raise ValueError('INVALID_EXCERPT')
        r, o = proposal.relation, proposal.origin
        role = dict(subject=r.subject, predicate=r.predicate, object=r.object,
                    polarity='negative' if r.negative else 'positive',
                    modality=o.modality, evidence_ref=o.evidence_id, episode=episode_id)
        roles.append(role)
        lines.append(_json(dict(roles=role, excerpt=excerpt)))
    text = '\n'.join(lines)
    key = _digest(text)
    units, start = [], 0
    for role, line in zip(roles, lines):
        end = start + len(line)
        units.append(dict(kind='relation', roles=dict(role, reconstruction_key=key),
                          gloss='', start=start, end=end))
        start = end + 1
    stored = memory.conceptual_index.ingest(
        'mrc_lab_' + _digest(session), kind='document',
        reference='mem002:' + key, label='MEM-002 host proposals', text=text, proposals=units)
    return dict(key=key, source_id=stored['source_id'], count=len(units),
                facts_verified=False, execution_authorized=False)


def recall(memory, session, episode_id, receipt, *, visual=False):
    """Recover linked views; semantic excerpts and typed relations are not facts."""
    node = _episode(memory, session, episode_id)
    key, source_id, count = receipt['key'], receipt['source_id'], receipt['count']
    if not isinstance(key, str) or len(key) != 64 or type(count) is not int or not 1 <= count <= 32:
        raise ValueError('INVALID_RECEIPT')
    scope = 'mrc_lab_' + _digest(session)
    index = memory.conceptual_index
    rows = index.query(scope, key, role='reconstruction_key', limit=32, source_kind='document')
    if len(rows) != count or any(row['source_id'] != source_id for row in rows):
        raise ValueError('INCOMPLETE_RECONSTRUCTION')
    lines, semantic, conceptual = [], [], []
    for row in rows:
        line = index.evidence(scope, row['unit_id'])
        if not isinstance(line, str):
            raise ValueError('EVIDENCE_UNAVAILABLE')
        payload = json.loads(line)
        roles = dict(row['roles'])
        if roles.pop('reconstruction_key', None) != key or roles != payload['roles'] or roles['episode'] != episode_id:
            raise ValueError('EVIDENCE_MISMATCH')
        lines.append(line)
        evidence = dict(unit_id=row['unit_id'], source_id=source_id, origin=roles['evidence_ref'],
                        modality=roles['modality'], status='RECALLED_PROPOSAL')
        semantic.append(dict(text=payload['excerpt'], evidence=evidence.copy()))
        conceptual.append(dict(subject=roles['subject'], predicate=roles['predicate'],
                               object=roles['object'], negative=roles['polarity']=='negative',
                               evidence=evidence.copy()))
    if _digest('\n'.join(lines)) != key:
        raise ValueError('EVIDENCE_MISMATCH')
    result = dict(episode_id=episode_id, semantic=semantic, conceptual=conceptual,
                  visual={'status': 'NOT_REQUESTED'}, audio={'status': 'NOT_IMPLEMENTED'},
                  facts_verified=False, execution_authorized=False)
    if visual:
        if node['context'] != 'moac-contours-1':
            result['visual'] = {'status': 'UNAVAILABLE'}
        else:
            from moac_visual_codec import recall_scene
            image, observed = recall_scene(memory, episode_id, session)
            result['visual'] = dict(status='RECONSTRUCTED' if observed['consistent'] else 'INCONCLUSIVE',
                                    image=image, receipt=observed, original_raster_verified=False)
    return result


def associative_hint(reconstructed, session, vsa):
    """Use existing role-bound FHRR as a lossy hint, never as recalled facts."""
    from abstract_understanding import Relation, relation_vector
    vectors = [relation_vector(Relation(r['subject'], r['predicate'], r['object'],
                                        session, r['negative']), vsa)
               for r in reconstructed['conceptual']]
    if not vectors:
        raise ValueError('NO_RELATIONS')
    return vsa.bundle(vectors)
