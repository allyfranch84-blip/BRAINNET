"""MEM-005: non-destructive source manifests and exact scoped recall in a lab.
No automatic retention, schema change, authority or production activation.
"""
import json
from pathlib import Path
import sqlite3
import zlib
from reconstructive_probe import _digest, _json, _episode

MAX_SOURCES = 16


def _guard(memory, session):
    if Path(memory.db_path).name != 'hmem_test.db':
        raise ValueError('EXPERIMENTAL_HMEM_REQUIRED')
    if not isinstance(session, str) or not session.strip() or len(session) > 128:
        raise ValueError('INVALID_SESSION')
    return 'retention_lab_' + _digest(session)


def _fingerprint(node):
    return _digest(_json(node))


def consolidate(memory, session, concept, episode_ids):
    """Index source identities/digests in the existing ConceptualIndex; preserve originals.

    Caller selects a bounded batch in an isolated store with no concurrent writers.
    The manifest is a proposal about a collection, not a semantic generalization.
    """
    scope = _guard(memory, session)
    if not isinstance(concept, str) or not concept.strip() or len(concept) > 256:
        raise ValueError('INVALID_CONCEPT')
    if not isinstance(episode_ids, (list, tuple)) or not 1 <= len(episode_ids) <= MAX_SOURCES:
        raise ValueError('SOURCE_BUDGET')
    if any(not isinstance(e, str) or not e or len(e) > 128 for e in episode_ids) or len(set(episode_ids)) != len(episode_ids):
        raise ValueError('INVALID_SOURCE_IDS')
    sources = []
    for eid in sorted(episode_ids):
        node = _episode(memory, session, eid)
        if node['concept'] != concept:
            raise ValueError('CONCEPT_MISMATCH')
        sources.append(dict(node_id=eid, digest=_fingerprint(node)))
    text = _json(dict(version=1, concept=concept, sources=sources))
    key = _digest(text)
    proposal = dict(kind='relation', roles=dict(subject=concept,
                    predicate='has_consolidation_manifest', object=key,
                    manifest_key=key), gloss='', start=0, end=len(text))
    stored = memory.conceptual_index.ingest(scope, kind='document',
                reference='mem005:' + key, label='Source preservation manifest',
                text=text, proposals=[proposal])
    return dict(key=key, source_id=stored['source_id'], count=len(sources),
                facts_verified=False, execution_authorized=False)


def restore(memory, session, receipt):
    """Fail closed on missing, changed or ambiguous evidence; do not repair or delete."""
    scope = _guard(memory, session)
    key, sid, count = receipt['key'], receipt['source_id'], receipt['count']
    if not isinstance(key, str) or len(key) != 64 or type(count) is not int or not 1 <= count <= MAX_SOURCES:
        raise ValueError('INVALID_RECEIPT')
    index = memory.conceptual_index
    try:
        rows = index.query(scope, key, role='manifest_key', limit=2, source_kind='document')
        if len(rows) != 1 or rows[0]['source_id'] != sid:
            raise ValueError('MANIFEST_UNAVAILABLE')
        text = index.evidence(scope, rows[0]['unit_id'])
        if not isinstance(text, str) or _digest(text) != key:
            raise ValueError('MANIFEST_CORRUPT')
        manifest = json.loads(text)
        sources = manifest['sources']
        if manifest['version'] != 1 or len(sources) != count:
            raise ValueError('MANIFEST_CORRUPT')
        episodes = []
        for source in sources:
            node = _episode(memory, session, source['node_id'])
            if node['concept'] != manifest['concept'] or _fingerprint(node) != source['digest']:
                raise ValueError('SOURCE_CHANGED')
            episodes.append(node)
    except (ValueError, KeyError, TypeError, sqlite3.Error, zlib.error):
        return dict(status='EVIDENCE_UNAVAILABLE', episodes=[], facts_verified=False,
                    execution_authorized=False)
    return dict(status='RECALLED_SOURCES', episodes=episodes, facts_verified=False,
                execution_authorized=False)


def exact_recall(memory, session, concept, *, limit=16):
    """Exact case-sensitive label and session, no LIKE or nearest-vector fallback.

    Truncation is explicit. This is an experimental adapter, not the legacy API.
    """
    _guard(memory, session)
    if not isinstance(concept, str) or not concept.strip() or len(concept) > 256:
        raise ValueError('INVALID_CONCEPT')
    if type(limit) is not int or not 1 <= limit <= 32:
        raise ValueError('INVALID_LIMIT')
    try:
        rows = memory._conn.execute(
            'SELECT node_id FROM hmem_nodes WHERE session_id = ? COLLATE BINARY '
            'AND concept_label = ? COLLATE BINARY ORDER BY timestamp DESC, node_id ASC LIMIT ?',
            (session, concept, limit + 1)).fetchall()
        episodes = [_episode(memory, session, row[0]) for row in rows[:limit]]
        if any(node['concept'] != concept for node in episodes):
            raise ValueError('CONCEPT_MISMATCH')
    except (ValueError, KeyError, TypeError, sqlite3.Error):
        return dict(status='EVIDENCE_UNAVAILABLE', episodes=[], truncated=False,
                    facts_verified=False, execution_authorized=False)
    return dict(status='RECALLED_SOURCES' if episodes else 'NOT_FOUND', episodes=episodes,
                truncated=len(rows) > limit, facts_verified=False, execution_authorized=False)
