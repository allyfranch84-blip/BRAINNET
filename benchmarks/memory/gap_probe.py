"""MEM-004: bounded category-to-instance completion; proposals, not memories."""
import sqlite3
import zlib
from reconstructive_probe import _digest, recall

TRANSFERABLE = frozenset(('has_part', 'has_function'))
LIMIT = 32


def complete_gap(memory, session, episode_id, receipt, subject, predicate):
    """Use explicit category identity and stored proposals; never modify an episode.

    The caller supplies the missing slot. This does not establish that the
    slot is absent in the world, or that category properties apply universally.
    Source and target must be in the same experimental session. No inference
    of identity, cause, or action authority. Assumes no concurrent writers.
    """
    if predicate not in TRANSFERABLE or not isinstance(subject, str) or not subject.strip():
        raise ValueError('INVALID_SLOT')
    target = recall(memory, session, episode_id, receipt)
    result = dict(status='ABSTAIN', remembered=target, hypotheses=[], conflicts=[],
                  facts_verified=False, execution_authorized=False)
    relations = target['conceptual']
    if any(r['subject'] == subject and r['predicate'] == predicate for r in relations):
        result['status'] = 'SLOT_ALREADY_REPRESENTED'
        return result
    categories = [r for r in relations if r['subject'] == subject and r['predicate'] == 'is_a']
    positive = {r['object'] for r in categories if not r['negative']}
    negative = {r['object'] for r in categories if r['negative']}
    if len(positive) != 1 or positive & negative:
        return result
    category = next(iter(positive))
    if category == subject:
        return result
    anchors = [r['evidence'] for r in categories if r['object'] == category and not r['negative']]
    index = memory.conceptual_index
    scope = 'mrc_lab_' + _digest(session)
    try:
        rows = index.query(scope, category, role='subject', limit=LIMIT, source_kind='document')
        if len(rows) >= LIMIT:
            result['status'] = 'SEARCH_INCOMPLETE'
            return result
        groups = {(r['roles']['reconstruction_key'], r['source_id'], r['roles']['episode']) for r in rows}
        candidates = {}
        for key, sid, eid in sorted(groups):
            if eid == episode_id:
                continue
            units = index.query(scope, key, role='reconstruction_key', limit=LIMIT, source_kind='document')
            source = recall(memory, session, eid, dict(key=key, source_id=sid, count=len(units)))
            for rel in source['conceptual']:
                if rel['subject'] != category or rel['predicate'] != predicate:
                    continue
                evidence = dict(rel['evidence'], episode_id=eid)
                item = candidates.setdefault(rel['object'], {False: [], True: []})
                item[rel['negative']].append(evidence)
    except (ValueError, KeyError, TypeError, sqlite3.Error, zlib.error):
        result['status'] = 'EVIDENCE_UNAVAILABLE'
        return result
    for obj, evidence in sorted(candidates.items()):
        if evidence[False] and evidence[True]:
            result['conflicts'].append(dict(object=obj, support=evidence[False], opposition=evidence[True]))
        elif evidence[False]:
            result['hypotheses'].append(dict(subject=subject, predicate=predicate, object=obj,
                negative=False, status='INFERRED_HYPOTHESIS', rule='CATEGORY_PROPERTY_TRANSFER',
                category=category, category_evidence=anchors, source_evidence=evidence[False],
                facts_verified=False, execution_authorized=False))
    if result['conflicts']:
        result['status'] = 'CONFLICT'
        result['hypotheses'] = []
    elif result['hypotheses']:
        result['status'] = 'HYPOTHESES_AVAILABLE'
    return result
