"""Query-conditioned producer attention, experimental and read-only."""
from threading import Lock
from time import monotonic, perf_counter
import numpy as np


class ShadowAttention:
    def __init__(self, *, clock=monotonic, interval=.25, strength=.15):
        self.clock = clock
        self.interval = max(.05, float(interval))
        self.strength = min(.25, max(0., float(strength)))
        self._lock = Lock()
        self._last = None
        self._counts = dict(evaluated=0, changed=0, changed_vs_uniform=0, skipped=0, invalid=0, reference_cases=0, baseline_reference_hits=0, uniform_reference_hits=0, focused_reference_hits=0)
        self._latest = None

    def _count(self, key):
        with self._lock:
            self._counts[key] += 1

    def capture(self, scoped, task_id, n):
        if not 2 <= n <= 64:
            self._count('skipped')
            return None
        with self._lock:
            now = self.clock()
            if self._last is not None and now-self._last < self.interval:
                self._counts['skipped'] += 1
                return None
            self._last = now
        parts = scoped.producer_vectors(task_id=task_id)
        if not parts:
            self._count('skipped')
            return None
        return parts

    def compare(self, scores, candidates, query, parts, *, reference_index=None):
        if not parts:
            return
        started = perf_counter()
        try:
            from wave_scope import PRODUCERS
            n = len(scores)
            q = np.asarray(query, dtype=np.complex64)
            base = np.asarray(scores, dtype=np.float64)
            if not 2 <= n <= 64 or len(candidates) != n or base.shape != (n,) or not np.isfinite(base).all() or np.any(np.diff(base)>0):
                raise ValueError('invalid ranking')
            if q.ndim != 1 or not 0 < q.size <= 16384 or not np.isfinite(q).all() or not 0 < len(parts) <= len(PRODUCERS):
                raise ValueError('invalid context')
            qnorm = float(np.linalg.norm(q.astype(np.complex128)))
            if qnorm <= 1e-12:
                raise ValueError('zero query')
            q = q / qnorm
            uniform = np.zeros_like(q)
            focused = np.zeros_like(q)
            gates = {}
            for name, part in sorted(parts.items()):
                p = np.asarray(part, dtype=np.complex64)
                if name not in PRODUCERS or p.shape != q.shape or not np.isfinite(p).all():
                    raise ValueError('invalid producer')
                norm = float(np.linalg.norm(p.astype(np.complex128)))
                if norm > 1.00001:
                    raise ValueError('invalid producer norm')
                alignment = float(np.clip(np.vdot(q, p).real / norm, -1., 1.)) if norm > 1e-12 else 0.
                gate = max(0., alignment)
                uniform += p
                focused += gate*p
                gates[name] = {'alignment':alignment, 'gate':gate, 'activation_norm':norm}
            uniform /= len(PRODUCERS)
            focused /= len(PRODUCERS)
            u, f = [], []
            for candidate in candidates:
                v = np.asarray(candidate, dtype=np.complex64)
                if v.shape != q.shape or not np.isfinite(v).all():
                    raise ValueError('invalid candidate')
                norm = float(np.linalg.norm(v.astype(np.complex128)))
                if norm <= 1e-12:
                    raise ValueError('zero candidate')
                v = v/norm
                u.append(float(np.vdot(uniform,v).real))
                f.append(float(np.vdot(focused,v).real))
            us = base + self.strength*np.asarray(u)
            fs = base + self.strength*np.asarray(f)
            uw, fw = int(np.argmax(us)), int(np.argmax(fs))
            reference = type(reference_index) is int and 0 <= reference_index < n
            receipt = {'candidates':n, 'gates':gates, 'focused_top_changed':fw!=0,
                       'focused_differs_from_uniform':fw!=uw, 'reference_available':reference,
                       'reference_is_exact_identity_not_semantic_truth':True,
                       'elapsed_ms':(perf_counter()-started)*1000}
        except Exception:
            self._count('invalid')
            return
        with self._lock:
            self._counts['evaluated'] += 1
            self._counts['changed'] += int(fw!=0)
            self._counts['changed_vs_uniform'] += int(fw!=uw)
            if reference:
                self._counts['reference_cases'] += 1
                self._counts['baseline_reference_hits'] += int(reference_index==0)
                self._counts['uniform_reference_hits'] += int(reference_index==uw)
                self._counts['focused_reference_hits'] += int(reference_index==fw)
            self._latest = receipt

    def snapshot(self):
        from copy import deepcopy
        with self._lock:
            return {'schema':'waves.attention.v1', 'status':'EXPERIMENTAL', 'strength':self.strength,
                    'counts':dict(self._counts), 'latest':deepcopy(self._latest),
                    'production_result_changed':False, 'action_authorized':False}
