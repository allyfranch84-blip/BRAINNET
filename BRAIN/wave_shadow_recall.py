"""Bounded shadow comparison; never selects the production memory result."""
from threading import Lock
from time import monotonic, perf_counter
import numpy as np


class ShadowRecall:
    def __init__(self, *, clock=monotonic, interval=.25, strength=.15, max_candidates=64):
        self.clock = clock
        self.interval = max(.05, float(interval))
        self.strength = min(.25, max(0., float(strength)))
        self.max_candidates = max(2, min(64, int(max_candidates)))
        self._lock = Lock()
        self._last_capture = None
        self._counts = dict(evaluated=0, changed=0, no_context=0, insufficient=0, oversized=0, invalid=0, throttled=0)
        self._latest = None

    def _count(self, key):
        with self._lock:
            self._counts[key] += 1

    def capture(self, active, candidate_count, *, task_id=None):
        """Take context before encoding the query, not after it."""
        if candidate_count < 2:
            self._count('insufficient')
            return None
        if candidate_count > self.max_candidates:
            self._count('oversized')
            return None
        with self._lock:
            now = self.clock()
            if self._last_capture is not None and now-self._last_capture < self.interval:
                self._counts['throttled'] += 1
                return None
            self._last_capture = now
        context = active.context_vector(task_id=task_id) if task_id is not None else active.context_vector()
        if context is None or not np.any(context):
            self._count('no_context')
            return None
        return context

    def compare(self, baseline_scores, candidates, context):
        """Scores and candidates are in production ranking order; no labels retained."""
        started = perf_counter()
        n = len(baseline_scores)
        if context is None:
            return
        if not 2 <= n <= self.max_candidates or len(candidates) != n:
            self._count('invalid')
            return
        try:
            c = np.asarray(context, dtype=np.complex64)
            scores = np.asarray(baseline_scores, dtype=np.float64)
            if c.ndim != 1 or not 0 < c.size <= 16384 or not np.isfinite(c).all() or not np.isfinite(scores).all() or scores.shape != (n,) or np.any(np.diff(scores)>0):
                raise ValueError('invalid comparison')
            if np.linalg.norm(c)>1.00001:
                raise ValueError('invalid context norm')
            additions = []
            for candidate in candidates:
                v = np.asarray(candidate, dtype=np.complex64)
                if v.shape != c.shape or not np.isfinite(v).all():
                    raise ValueError('invalid candidate')
                norm = float(np.linalg.norm(v.astype(np.complex128)))
                if norm <= 1e-12:
                    raise ValueError('zero candidate')
                additions.append(self.strength * float(np.vdot(c, v/norm).real))
            alternative = scores + additions
            order = sorted(range(n), key=lambda i: (-alternative[i], i))
            winner = order[0]
            receipt = {'candidates': n, 'top_changed': winner != 0,
                       'baseline_top_rank_in_shadow': order.index(0)+1,
                       'baseline_margin': float(scores[0]-scores[1]),
                       'shadow_margin': float(alternative[order[0]]-alternative[order[1]]),
                       'shadow_winner_baseline_score': float(scores[winner]),
                       'elapsed_ms': (perf_counter()-started)*1000}
        except Exception:
            self._count('invalid')
            return
        with self._lock:
            self._counts['evaluated'] += 1
            self._counts['changed'] += int(receipt['top_changed'])
            self._latest = receipt

    def snapshot(self):
        with self._lock:
            return {'schema':'waves.shadow_recall.v1', 'source':'situation_index',
                    'status':'EXPERIMENTAL', 'strength':self.strength,
                    'counts':dict(self._counts), 'latest':dict(self._latest) if self._latest else None,
                    'ground_truth_available':False, 'production_result_changed':False,
                    'action_authorized':False}
