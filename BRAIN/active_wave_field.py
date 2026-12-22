"""Experimental bounded FHRR working field; no decision or action authority."""
from threading import Lock
from time import monotonic
import math
import numpy as np

OPERATIONS = frozenset(('generation', 'binding', 'unbinding', 'bundling', 'phase'))


class ActiveWaveField:
    """Latest normalized vector per operation, with analytic temporal decay.

    All scores are experimental mathematical measures, not sensor amplitudes.
    No artificial phase rotation or background worker is required.
    """
    def __init__(self, *, clock=monotonic, half_life=2.0, ttl=12.0, max_dimensions=16384):
        if not math.isfinite(half_life) or not math.isfinite(ttl) or half_life <= 0 or ttl <= 0:
            raise ValueError('invalid temporal parameters')
        self.clock = clock
        self.half_life = float(half_life)
        self.ttl = float(ttl)
        self.max_dimensions = max(1, min(16384, int(max_dimensions)))
        self._lock = Lock()
        self._slots = {}
        self._dimension = None
        self._sequence = 0

    def _normalize(self, vector):
        a = np.asarray(vector)
        if a.ndim != 1 or not 0 < a.size <= self.max_dimensions:
            return None
        if a.dtype.kind not in 'fciu' or not np.all(np.isfinite(a)):
            return None
        a = a.astype(np.complex64, copy=True)
        norm = float(np.linalg.norm(a.astype(np.complex128)))
        if not math.isfinite(norm) or norm <= 1e-12:
            return None
        a /= norm
        a.setflags(write=False)
        return a

    def _weight(self, age):
        return 2.0 ** (-age / self.half_life)

    @staticmethod
    def _correlation(a, b):
        return float(np.clip(np.vdot(a, b).real, -1.0, 1.0))

    def ingest(self, operation, vector, *, sequence, captured_at):
        if (operation not in OPERATIONS and operation != 'visual_peripheral') or type(sequence) is not int or sequence <= 0:
            return False
        now = self.clock()
        if not math.isfinite(captured_at) or not 0 <= now - captured_at <= self.ttl:
            return False
        a = self._normalize(vector)
        if a is None or not self._lock.acquire(blocking=False):
            return False
        try:
            if sequence <= self._sequence or (self._dimension is not None and a.size != self._dimension):
                return False
            previous = self._slots.get(operation)
            if previous is not None and captured_at < previous[0]:
                return False
            self._dimension = a.size
            self._slots[operation] = (captured_at, sequence, a)
            self._sequence = sequence
            return True
        finally:
            self._lock.release()

    def _active(self, now=None):
        with self._lock:
            now = self.clock() if now is None else now
            expired = [k for k, (t, _, _) in self._slots.items() if now - t > self.ttl]
            for k in expired:
                del self._slots[k]
            slots = [(k, seq, now-t, a) for k, (t, seq, a) in self._slots.items() if 0 <= now-t <= self.ttl]
            return slots, self._sequence, self._dimension

    def context_vector(self):
        """Independent bounded composite retaining absolute temporal decay."""
        slots, _, _ = self._active()
        if not slots:
            return None
        result = np.zeros_like(slots[0][3])
        for _, _, age, vector in slots:
            result += vector * self._weight(age)
        return result / len(OPERATIONS)

    def temporal_contexts(self, frequency_hz, *, now=None):
        """Explicit laboratory ablation over ONE existing retained snapshot.
        Static, decay, and decay+phase use identical slots and normalization.
        No mutation of stored vectors, new field, oscillator worker or authority.
        Frequency is an experimental input, not a measured physical quantity.
        """
        slots, _, dimension = self._active(now)
        if not slots:
            return None
        f = np.asarray(frequency_hz, dtype=np.float64)
        if (f.shape not in ((), (dimension,)) or not np.isfinite(f).all()
                or np.any(np.abs(f) > 4.0)):
            raise ValueError("INVALID_EXPERIMENTAL_FREQUENCY")
        from waves import evolve_phasors
        static = np.zeros(dimension, dtype=np.complex128)
        decay = np.zeros_like(static)
        phase = np.zeros_like(static)
        for _, _, age, vector in slots:
            weight = self._weight(age)
            static += vector
            decay += weight * vector
            phase += weight * evolve_phasors(vector, f, age)
        return {k:v/len(OPERATIONS) for k,v in
                (("static",static),("decay",decay),("phase",phase))}

    def rank(self, query):
        """Compare plain signed cosine and recency-weighted signed cosine."""
        q = self._normalize(query)
        slots, _, dimension = self._active()
        if q is None or q.size != dimension:
            return []
        rows = []
        for name, seq, age, vector in slots:
            cosine = self._correlation(q, vector)
            weight = self._weight(age)
            rows.append({'operation': name, 'sequence': seq, 'cosine': cosine,
                         'activation': weight, 'weighted_score': cosine * weight})
        return sorted(rows, key=lambda r: (-r['weighted_score'], r['operation']))

    def snapshot(self, samples=96):
        slots, seq, dimension = self._active()
        channels, pairs, composite = [], [], None
        indices = np.linspace(0, dimension-1, min(dimension, max(1, min(128, int(samples)))), dtype=int) if slots else None
        for name, source_seq, age, vector in slots:
            weight = self._weight(age)
            contribution = vector * weight
            projected = contribution[indices] * (math.sqrt(dimension)/len(OPERATIONS))
            channels.append({'operation': name, 'sequence': source_seq,
                             'age_ms': age*1000, 'activation': weight,
                             'indices': indices.tolist(), 'real': projected.real.tolist(),
                             'imag': projected.imag.tolist(), 'rms': float(weight/len(OPERATIONS))})
            composite = contribution if composite is None else composite + contribution
        for i, (a, _, _, av) in enumerate(slots):
            for b, _, _, bv in slots[i+1:]:
                pairs.append({'a': a, 'b': b, 'cosine': self._correlation(av, bv)})
        field = None
        if composite is not None:
            # Retain the five-operation reference scale even with a visual contribution.
            # Do not divide by current total activation: that would hide decay.
            composite = composite * (math.sqrt(dimension)/len(OPERATIONS))
            sample = composite[indices]
            field = {'indices': indices.tolist(), 'real': sample.real.tolist(),
                     'imag': sample.imag.tolist(), 'rms': float(np.linalg.norm(composite)/math.sqrt(dimension))}
        return {'schema': 'waves.active.v1', 'status': 'EXPERIMENTAL' if slots else 'EMPTY',
                'sequence': seq, 'dimensions': dimension, 'half_life_s': self.half_life,
                'ttl_s': self.ttl, 'channels': channels, 'associations': pairs, 'field': field,
                'retained_bytes': sum(a.nbytes for _, _, _, a in slots), 'action_authorized': False}
