"""MEM-007: bounded approximate cue candidates, never an identity confirmation."""
from pathlib import Path
import math
import sqlite3
import zlib
from reconstructive_probe import _digest, recall

LIMIT = 32


def propose(memory, session, *, anchor_role, anchor, predicate, negative, hint,
            vsa, threshold=.45, margin=.12):
    """Exact directed relation constraints + lexical FHRR on the missing role.

    The host supplies a canonical anchor, predicate, polarity, and a soft lexical
    cue for the opposite role. The score is NOT a probability or semantic
    similarity. Only candidate identities are returned, even for exact hints.
    No global search, persistence, fact promotion or authorization. Isolated DB.
    """
    from abstract_understanding import PREDICATES
    if Path(memory.db_path).name != 'hmem_test.db':
        raise ValueError('EXPERIMENTAL_HMEM_REQUIRED')
    if anchor_role not in ('subject', 'object') or predicate not in PREDICATES or type(negative) is not bool:
        raise ValueError('INVALID_RELATION')
    for value in (session, anchor, hint):
        if not isinstance(value, str) or not value.strip() or len(value) > 128:
            raise ValueError('INVALID_CUE')
    for value in (threshold, margin):
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 1:
            raise ValueError('INVALID_POLICY')
    def out(status, candidates=()):
        return dict(status=status, candidates=list(candidates), facts_verified=False,
                    identity_verified=False, execution_authorized=False)
    opposite = 'object' if anchor_role == 'subject' else 'subject'
    scope = 'mrc_lab_' + _digest(session)
    index = memory.conceptual_index
    try:
        rows = index.query(scope, anchor, role=anchor_role, limit=LIMIT, source_kind='document')
        if len(rows) >= LIMIT:
            return out('SEARCH_INCOMPLETE')
        groups = {(row['roles']['reconstruction_key'], row['source_id'], row['roles']['episode'])
                  for row in rows}
        role = vsa.generate_vector('P61:role:' + opposite)
        cue = vsa.bind(role, vsa.text_to_hypervector(hint))
        candidates = []
        polarities = {}
        for key, sid, eid in sorted(groups):
            units = index.query(scope, key, role='reconstruction_key', limit=LIMIT, source_kind='document')
            rec = recall(memory, session, eid, dict(key=key, source_id=sid, count=len(units)))
            # Preserve exact identities, direction and polarity. Do not resolve contradictions by score.
            relevant = [r for r in rec['conceptual'] if r[anchor_role] == anchor and r['predicate'] == predicate]
            for rel in relevant:
                polarities.setdefault(rel[opposite], set()).add(rel['negative'])
                if rel['negative'] != negative:
                    continue
                target = rel[opposite]
                vec = vsa.bind(role, vsa.text_to_hypervector(target))
                score = float(vsa.similarity(cue, vec))
                if not math.isfinite(score):
                    return out('EVIDENCE_UNAVAILABLE')
                candidates.append(dict(episode_id=eid, source_id=sid, key=key,
                    unit_id=rel['evidence']['unit_id'], score=score,
                    exact_hint=(hint == target)))
    except (ValueError, KeyError, TypeError, sqlite3.Error, zlib.error):
        return out('EVIDENCE_UNAVAILABLE')
    if any(len(p) > 1 for p in polarities.values()):
        return out('CONFLICT')
    candidates.sort(key=lambda c: (-c['score'], c['key'], c['unit_id']))
    if not candidates or candidates[0]['score'] < threshold:
        return out('ABSTAIN')
    if len(candidates) > 1 and candidates[0]['score'] - candidates[1]['score'] < margin:
        return out('AMBIGUOUS', candidates[:2])
    return out('CANDIDATE_ONLY', candidates[:1])
