"""MEM-003: bounded cue recovery over MEM-002 proposals, not a runtime route."""
from pathlib import Path
import sqlite3
import zlib
from reconstructive_probe import _digest, recall, associative_hint

FIELDS = {'subject', 'predicate', 'object', 'negative'}
LIMIT = 32


def _validate(cues):
    if not isinstance(cues, (list, tuple)) or not 1 <= len(cues) <= 8:
        raise ValueError('CUE_BUDGET')
    for cue in cues:
        if not isinstance(cue, dict) or not set(cue) <= FIELDS or not {'subject', 'object'} & set(cue):
            raise ValueError('INVALID_CUE')
        for field, value in cue.items():
            if field == 'negative':
                if type(value) is not bool:
                    raise ValueError('INVALID_POLARITY')
            elif not isinstance(value, str) or not value.strip() or len(value) > 256:
                raise ValueError('INVALID_CUE_VALUE')


def _out(status, candidates=(), memory=None):
    return dict(status=status, candidates=list(candidates), memory=memory,
                facts_verified=False, execution_authorized=False)


def recover(memory, session, cues, *, vsa=None, visual=False):
    """Exact identity anchors first; optional HDC ranks candidates, never decides.

    A saturated anchor is not proof of complete search. Do not choose among
    multiple receipts or recover through a stale/corrupt source. This lab
    assumes an isolated store with no concurrent writers.
    """
    _validate(cues)
    if Path(memory.db_path).name != 'hmem_test.db':
        raise ValueError('EXPERIMENTAL_HMEM_REQUIRED')
    if not isinstance(session, str) or not session.strip() or len(session) > 128:
        raise ValueError('INVALID_SESSION')
    index = memory.conceptual_index
    scope = 'mrc_lab_' + _digest(session)
    try:
        anchors = [index.query(scope, cue[role], role=role, limit=LIMIT, source_kind='document')
                   for cue in cues for role in ('subject', 'object') if role in cue]
    except (sqlite3.Error, ValueError):
        return _out('EVIDENCE_UNAVAILABLE')
    complete = [rows for rows in anchors if len(rows) < LIMIT]
    if not complete:
        return _out('SEARCH_INCOMPLETE')
    seeds = min(complete, key=len)
    groups = set()
    for row in seeds:
        roles = row['roles']
        key, eid = roles.get('reconstruction_key'), roles.get('episode')
        if not key or not eid:
            return _out('EVIDENCE_UNAVAILABLE')
        groups.add((key, row['source_id'], eid))
    matches = []
    for key, sid, eid in sorted(groups):
        try:
            rows = index.query(scope, key, role='reconstruction_key', limit=LIMIT, source_kind='document')
            receipt = dict(key=key, source_id=sid, count=len(rows))
            reconstructed = recall(memory, session, eid, receipt)
        except (ValueError, KeyError, TypeError, sqlite3.Error, zlib.error):
            return _out('EVIDENCE_UNAVAILABLE')
        if all(any(all(r.get(k) == v for k, v in cue.items())
                   for r in reconstructed['conceptual']) for cue in cues):
            info = dict(episode_id=eid, source_id=sid, key=key)
            if vsa is not None:
                # Existing P61 role vocabulary; partial cues never invent missing roles.
                pairs = []
                for cue in cues:
                    for role, value in sorted(cue.items()):
                        if role == 'negative':
                            role, value = 'polarity', 'negative' if value else 'positive'
                        pairs.append(vsa.bind(vsa.generate_vector('P61:role:' + role),
                                              vsa.generate_vector('P61:value:' + value)))
                hint = vsa.bundle(pairs)
                info['association_score'] = float(vsa.similarity(hint, associative_hint(reconstructed, session, vsa)))
            matches.append((info, reconstructed, receipt))
    matches.sort(key=lambda item: (-item[0].get('association_score', 0.0), item[0]['key']))
    candidates = [item[0] for item in matches]
    if not matches:
        return _out('NOT_FOUND')
    if len(matches) != 1:
        return _out('AMBIGUOUS', candidates)
    info, reconstructed, receipt = matches[0]
    if visual:
        try:
            reconstructed = recall(memory, session, info['episode_id'], receipt, visual=True)
        except (ValueError, KeyError, TypeError, sqlite3.Error, zlib.error):
            return _out('EVIDENCE_UNAVAILABLE')
    return _out('RECALLED_PROPOSAL', candidates, reconstructed)
