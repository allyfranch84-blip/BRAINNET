"""Experimental masked-cue completion; never replaces production memory."""
from copy import deepcopy
from threading import Lock
from time import monotonic, perf_counter
import numpy as np


def _cosine(a, b):
    den = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.clip(np.vdot(a, b).real / den, -1., 1.)) if den > 1e-12 else None


def complete_cue(cue, known, candidates, *, context=None, strength=.15,
                 minimum=.1, margin=.02):
    """Rank on observed coordinates only; fill missing coordinates from one candidate.

    Context is an optional pre-query task composite. No reference label is accepted.
    Thresholds are experimental, not calibrated probabilities.
    """
    q = np.asarray(cue, dtype=np.complex64)
    mask = np.asarray(known)
    if (q.ndim != 1 or not 2 <= q.size <= 16384 or mask.dtype != np.bool_
            or mask.shape != q.shape or not mask.any() or mask.all()
            or not np.isfinite(q[mask]).all() or np.linalg.norm(q[mask]) <= 1e-12
            or not 2 <= len(candidates) <= 64):
        raise ValueError('invalid partial cue')
    c = None if context is None else np.asarray(context, dtype=np.complex64)
    if c is not None and (c.shape != q.shape or not np.isfinite(c).all()
                          or np.linalg.norm(c) > 1.00001):
        raise ValueError('invalid context')
    vectors, scores, bonus = [], [], []
    for item in candidates:
        v = np.asarray(item, dtype=np.complex64)
        if v.shape != q.shape or not np.isfinite(v).all():
            raise ValueError('invalid candidate')
        score = _cosine(q[mask], v[mask])
        norm = float(np.linalg.norm(v))
        if score is None or norm <= 1e-12:
            raise ValueError('degenerate candidate')
        vectors.append(v)
        scores.append(score)
        bonus.append(0. if c is None else strength * float(np.vdot(c[~mask], v[~mask]/norm).real))
    def choose(ranking):
        order = sorted(range(len(ranking)), key=lambda i: (-ranking[i], i))
        top = order[0]
        gap = float(ranking[top]-ranking[order[1]])
        # Context alone cannot qualify an otherwise unsupported cue.
        accepted = scores[top] >= minimum and gap >= margin
        filled = None
        if accepted:
            filled = np.empty_like(q)
            filled[mask] = q[mask]
            filled[~mask] = vectors[top][~mask]
        return {'index': top if accepted else None, 'margin': gap, 'vector': filled}
    return choose(scores), (choose(np.asarray(scores)+bonus) if c is not None else None)


class ShadowReconstruction:
    def __init__(self, *, clock=monotonic, interval=1.):
        self.clock = clock
        self.interval = max(.25, float(interval))
        self._lock = Lock()
        self._last = None
        self._counts = dict(evaluated=0, skipped=0, invalid=0, partial_accepted=0,
                            contextual_cases=0, contextual_accepted=0,
                            reference_cases=0, full_reference_hits=0,
                            partial_reference_hits=0, contextual_reference_cases=0,
                            contextual_reference_hits=0)
        self._latest = None

    def compare(self, query, candidates, *, context=None, reference_index=None):
        with self._lock:
            now = self.clock()
            if not 2 <= len(candidates) <= 64 or (self._last is not None and now-self._last < self.interval):
                self._counts['skipped'] += 1
                return
            self._last = now
        started = perf_counter()
        try:
            q = np.asarray(query, dtype=np.complex64)
            if q.ndim != 1 or not 2 <= q.size <= 16384 or not np.isfinite(q).all():
                raise ValueError('invalid query')
            # Reproducible diagnostic mask, not a real sensor dropout.
            mask = np.zeros(q.size, dtype=bool)
            mask[np.random.default_rng(2026).permutation(q.size)[:q.size//2]] = True
            cue = np.zeros_like(q)
            cue[mask] = q[mask]
            partial, contextual = complete_cue(cue, mask, candidates, context=context)
            has_ref = type(reference_index) is int and 0 <= reference_index < len(candidates)
            def receipt(result):
                if result is None:
                    return None
                v = result['vector']
                return {'accepted': v is not None, 'margin': result['margin'],
                        'heldout_query_cosine': None if v is None else _cosine(v[~mask], q[~mask]),
                        'reference_hit': None if not has_ref else result['index']==reference_index}
            p, c = receipt(partial), receipt(contextual)
            row = {'candidates':len(candidates), 'known_fraction':float(mask.mean()),
                   'partial':p, 'contextual':c, 'reference_available':has_ref,
                   'full_reference_hit':reference_index==0 if has_ref else None,
                   'elapsed_ms':(perf_counter()-started)*1000}
        except Exception:
            with self._lock:
                self._counts['invalid'] += 1
            return
        with self._lock:
            counts = self._counts
            counts['evaluated'] += 1
            counts['partial_accepted'] += int(p['accepted'])
            if c is not None:
                counts['contextual_cases'] += 1
                counts['contextual_accepted'] += int(c['accepted'])
            if has_ref:
                counts['reference_cases'] += 1
                counts['full_reference_hits'] += int(reference_index==0)
                counts['partial_reference_hits'] += int(p['reference_hit'])
                if c is not None:
                    counts['contextual_reference_cases'] += 1
                    counts['contextual_reference_hits'] += int(c['reference_hit'])
            self._latest = row

    def snapshot(self):
        with self._lock:
            return {'schema':'waves.reconstruction.v1', 'status':'EXPERIMENTAL',
                    'method':'synthetic_mask_on_real_query', 'counts':dict(self._counts),
                    'latest':deepcopy(self._latest), 'production_result_changed':False,
                    'action_authorized':False}
