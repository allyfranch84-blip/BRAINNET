"""W7d.1: scoped structural proposals; experimental FHRR ranking in shadow.

No new facts, memory, planner, identity, or authority. The host must supply a
trusted D1 snapshot, live scope policy and cancellation check. Never log output.
"""
from collections import defaultdict
from itertools import combinations
from math import sqrt
from time import monotonic
import json

import numpy as np
from moac_conceptual_memory import PUBLIC_SCOPE
from moac_semantic import PUBLIC_URL

MAX_EDGES = 16
MAX_MATCHES = 128
MAX_PROPOSALS = 3
FLAGS = ('facts_verified', 'identity_verified', 'action_authorized')


class _Rejected(ValueError):
    pass


def _string(value, limit=256):
    return isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip())


def _receipt(status):
    return dict(schema='waves.hypothesis.v1', status=status, proposals=[],
                candidate_count=0, comparison='NOT_REQUESTED',
                shadow_proposals=[], time_context='TIME_UNAVAILABLE',
                **dict.fromkeys(FLAGS, False))


def _profiles(state, scope, allowed, guard):
    if (not isinstance(state, dict) or state.get('schema') not in ('mcoa.association.v1','waves.scope_review.v1')
            or state.get('objective') != 'RELATE_CONCEPTS'
            or any(state.get(k) is not False for k in FLAGS)):
        raise _Rejected('INVALID_REQUEST')
    if state.get('status') == 'BLOCKED_EVIDENCE':
        raise _Rejected('BLOCKED_EVIDENCE')
    allowed_status = (('REVIEW_WINDOW',) if state.get('schema')=='waves.scope_review.v1'
                      else ('NO_CONNECTION','CONNECTION_CANDIDATES','INSUFFICIENT_COVERAGE'))
    if state.get('status') not in allowed_status:
        raise _Rejected('INVALID_REQUEST')
    profiles = state.get('profiles')
    if not isinstance(profiles, list) or len(profiles) != 2:
        raise _Rejected('INVALID_REQUEST')
    if any(not isinstance(p, dict) or not _string(p.get('concept')) for p in profiles):
        raise _Rejected('INVALID_REQUEST')
    names = [p['concept'] for p in profiles]
    if names[0] == names[1]:
        raise _Rejected('INVALID_REQUEST')
    all_units = {}
    output = []
    for p in profiles:
        guard()
        if p.get('status') in ('TRUNCATED', 'AMBIGUOUS_SOURCE'):
            raise _Rejected('BLOCKED_EVIDENCE')
        if p.get('status') not in ('CANDIDATES', 'NO_USABLE_CANDIDATES'):
            raise _Rejected('INVALID_REQUEST')
        if any(type(p.get(k)) is not int or p[k] != 0
               for k in ('negative_count', 'qualified_count')):
            raise _Rejected('BLOCKED_EVIDENCE')
        rows = p.get('edges')
        if not isinstance(rows, list):
            raise _Rejected('INVALID_REQUEST')
        if len(rows) > MAX_EDGES:
            raise _Rejected('INCOMPLETE')
        if bool(rows) != (p['status'] == 'CANDIDATES'):
            raise _Rejected('INVALID_REQUEST')
        relations = {}
        for e in rows:
            guard()
            if not isinstance(e, dict) or e.get('kind') not in ('relation', 'facet'):
                raise _Rejected('INVALID_REQUEST')
            space = e.get('scope')
            if (space not in (scope, PUBLIC_SCOPE) or not allowed(space)
                    or state.get('schema')=='waves.scope_review.v1' and space!=scope):
                raise _Rejected('SCOPE_REJECTED')
            if e['kind'] == 'facet':
                continue
            fields = ('node', 'neighbor', 'subject', 'object', 'role', 'unit_id',
                      'source_id', 'reference', 'scope', 'evidence')
            if any(not _string(e.get(k), 8192 if k == 'evidence' else
                               2048 if k == 'reference' else 256) for k in fields):
                raise _Rejected('INVALID_REQUEST')
            if (space == PUBLIC_SCOPE and not PUBLIC_URL.fullmatch(e['reference'])
                    or space == scope and not e['reference'].startswith('ac01:')):
                raise _Rejected('INVALID_REQUEST')
            if e.get('polarity', 'positive') != 'positive' or e.get('qualifier'):
                raise _Rejected('BLOCKED_EVIDENCE')
            node = p['concept']
            s, o = e['subject'], e['object']
            if e['node'] != node or s == o or node not in (s, o):
                raise _Rejected('INVALID_REQUEST')
            direction, neighbor = ('out', o) if s == node else ('in', s)
            if e['neighbor'] != neighbor:
                raise _Rejected('INVALID_REQUEST')
            key = (space, e['unit_id'])
            content = tuple(e[k] for k in ('subject', 'role', 'object', 'source_id',
                                           'reference', 'evidence'))
            if key in all_units and all_units[key] != content:
                raise _Rejected('BLOCKED_EVIDENCE')
            all_units[key] = content
            # Exclude direct relations between the two focal concepts: they
            # are already a candidate connection, not separate premises.
            if neighbor in names:
                continue
            ref = {k: e[k] for k in ('scope', 'unit_id', 'source_id', 'reference',
                                     'subject', 'role', 'object')}
            relations[key] = ((direction, e['role']), neighbor, ref)
        output.append([relations[k] for k in sorted(relations)])
    if any(not p for p in output):
        raise _Rejected('INSUFFICIENT_EVIDENCE')
    return names, output


def _candidates(profiles, guard):
    # Candidate set independent of the ranker. All exact role matches,
    # then pairs of distinct predicates with consistent injective incidence.
    left, right = profiles
    features = [defaultdict(set), defaultdict(set)]
    for i, rows in enumerate(profiles):
        for role, neighbor, _ in rows:
            features[i][neighbor].add(role)
    matches = []
    for lr, ln, le in left:
        for rr, rn, re in right:
            if lr == rr:
                matches.append((lr, ln, rn, le, re))
                if len(matches) > MAX_MATCHES:
                    raise _Rejected('INCOMPLETE')
    result = []
    seen = set()
    for i, (a, b) in enumerate(combinations(matches, 2)):
        if i % 32 == 0:
            guard()
        if a[0][1] == b[0][1] or (a[1] == b[1]) != (a[2] == b[2]):
            continue
        refs = [a[3], a[4], b[3], b[4]]
        if len({(r['scope'], r['unit_id']) for r in refs}) != 4:
            continue
        # Deduplicate equivalent mappings with different source units; retain
        # deterministic first support, not a count of independent evidence.
        key = tuple(sorted((m[0], m[1], m[2]) for m in (a, b)))
        if key in seen:
            continue
        seen.add(key)
        if len(result) >= MAX_MATCHES:
            raise _Rejected('INCOMPLETE')
        result.append((key, (a, b)))
    return result, features


def _exact(a, b):
    return len(a & b) / sqrt(len(a) * len(b))


def _rank(candidates, features, similarity, guard):
    scores = []
    for key, matches in candidates:
        guard()
        # Same inputs and incidence constraints for both rankers.
        score = sum(similarity(features[0][ln], features[1][rn])
                    for _, ln, rn, _, _ in matches) / 2
        scores.append((score, key, matches))
    return sorted(scores, key=lambda row: (-row[0], row[1]))


def _project(ranked, names):
    return [dict(kind='POSSIBLE_ROLE_ANALOGY', concepts=list(names),
                 correspondences=[dict(direction=role[0], predicate=role[1],
                                       left_neighbor=ln, right_neighbor=rn,
                                       premises=[dict(le), dict(re)])
                                  for role, ln, rn, le, re in matches],
                 test='REVIEW_ORIGINAL_PREMISES_AND_CONTEXTUAL_IDENTITIES',
                 invalidated_by=['IDENTITY_MISMATCH', 'ROLE_MISMATCH',
                                 'OPPOSING_OR_QUALIFIED_EVIDENCE'],
                 **dict.fromkeys(FLAGS, False))
            for _, _, matches in ranked[:MAX_PROPOSALS]]


def _wave_similarity(engine, guard):
    dim = engine.dim
    if type(dim) is not int or not 32 <= dim <= 16384:
        raise ValueError('DIMENSION_LIMIT')
    keys, bundles = {}, {}

    def key(role, value):
        label = json.dumps(['waves:w7d', role, value], ensure_ascii=False)
        if label not in keys:
            guard()
            if len(keys) >= 32:
                raise ValueError('KEY_LIMIT')
            from wave_scope import wave_origin
            with wave_origin('unknown'):
                v = np.asarray(engine.generate_vector(label), dtype=np.complex64)
            if (v.shape != (dim,) or not np.isfinite(v).all()
                    or not np.allclose(np.abs(v), 1., atol=1e-4, rtol=0)):
                raise ValueError('INVALID_PHASOR')
            keys[label] = v
        return keys[label]

    def bundle(roles):
        frozen = frozenset(roles)
        if frozen not in bundles:
            guard()
            if len(bundles) >= 32:
                raise ValueError('BUNDLE_LIMIT')
            # Elementwise FHRR binding; use raw sum and L2 normalization
            # rather than phase-only bundle, for comparable cosine geometry.
            total = np.zeros(dim, dtype=np.complex64)
            for direction, predicate in sorted(frozen):
                total += key('direction', direction) * key('predicate', predicate)
            norm = float(np.linalg.norm(total))
            if not np.isfinite(norm) or norm <= 1e-8:
                raise ValueError('DEGENERATE_BUNDLE')
            bundles[frozen] = total / norm
        return bundles[frozen]

    def similarity(a, b):
        return float(np.real(np.vdot(bundle(a), bundle(b))))

    return similarity


def propose(state, *, scope, scope_allowed, check, engine=None,
            auxiliary=None, clock=monotonic, temporal_context=None):
    """Exact proposals by default, optional FHRR shadow on same candidates.

    Scope policy and check are required host callbacks; check raises on
    cancellation. No exception from check is intentionally swallowed here.
    Auxiliary session may absorb exceptions: recheck after its return.
    Returned references are task-private and not an export/log projection.
    """
    receipt = _receipt('INVALID_REQUEST')
    if not _string(scope) or scope == PUBLIC_SCOPE:
        return receipt

    def live():
        check()
        if not scope_allowed(scope):
            raise _Rejected('SCOPE_REJECTED')

    start = clock()

    def guard():
        live()
        if clock() - start >= .025:
            raise _Rejected('INCOMPLETE')

    try:
        live()
        names, profiles = _profiles(state, scope, scope_allowed, guard)
        candidates, features = _candidates(profiles, guard)
        if not candidates:
            guard()
            return _receipt('NO_SUPPORTED_PATTERN')
        exact = _rank(candidates, features, _exact, guard)
        receipt.update(status='PROPOSALS', candidate_count=len(candidates),
                       proposals=_project(exact, names))
        if engine is not None:
            receipt['comparison'] = 'UNAVAILABLE'
            if auxiliary is not None:
                def shadow():
                    return _rank(candidates, features, _wave_similarity(engine, guard), guard)
                experimental = auxiliary.run(shadow)
                live()
                if experimental is not None and clock() - start < .025:
                    receipt.update(comparison='SHADOW_COMPARED',
                                   shadow_proposals=_project(experimental, names))
        if temporal_context is not None and auxiliary is not None:
            from wave_hypothesis_attention import compare
            temporal = auxiliary.run(compare, exact, context=temporal_context,
                                     scope=scope, names=names, engine=engine,
                                     guard=guard, clock=clock)
            live()
            if temporal is not None and clock() - start < .025:
                receipt['time_context'] = temporal['status']
                receipt['temporal_comparison'] = temporal
        live()
        # Revalidate every source scope used by either ranking; revocation
        # of public access must also invalidate results with public premises.
        for rows in profiles:
            for _, _, ref in rows:
                if not scope_allowed(ref['scope']):
                    raise _Rejected('SCOPE_REJECTED')
        live()
        return receipt
    except _Rejected as error:
        return _receipt(str(error))
