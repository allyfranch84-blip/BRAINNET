"""Explicit producer attribution and bounded, task-isolated FHRR context."""
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from threading import Lock
from time import monotonic
import numpy as np
from active_wave_field import ActiveWaveField, OPERATIONS

PRODUCERS = frozenset(('situation', 'hmem', 'interface', 'vision', 'reasoning'))
task_scope = ContextVar('situation_task', default=None)
producer_scope = ContextVar('waves_producer', default='unknown')


def valid_task(task):
    return isinstance(task, str) and 0 < len(task) <= 128


@contextmanager
def wave_origin(producer):
    token = producer_scope.set(producer if producer in PRODUCERS else 'unknown')
    try:
        yield
    finally:
        producer_scope.reset(token)


def attributed(producer):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            with wave_origin(producer):
                return fn(*args, **kwargs)
        return wrapped
    return decorate


@contextmanager
def indexed_task(task):
    current = task_scope.get()
    token = task_scope.set(task if valid_task(task) and current in (None, task) else None)
    try:
        with wave_origin('situation'):
            yield
    finally:
        task_scope.reset(token)


class ScopedWaveField:
    """At most eight task/producer fields, each with five operation slots.

    Task identifiers remain in volatile keys, never in the public snapshot.
    No unscoped or unknown producer is eligible for shadow recall.
    """
    def __init__(self, *, clock=monotonic, interval=.25, ttl=12., max_fields=8):
        self.clock = clock
        self.interval = max(.05, float(interval))
        self.ttl = max(.1, min(12., float(ttl)))
        self.max_fields = max(1, min(8, int(max_fields)))
        self._lock = Lock()
        self._fields = OrderedDict()
        self._sequence = 0
        self._evicted = 0

    def _expire(self, now):
        for key, (_, last, _) in list(self._fields.items()):
            if now-last > self.ttl:
                del self._fields[key]

    def observe(self, operation, vector):
        task, producer = task_scope.get(), producer_scope.get()
        if not valid_task(task) or producer not in PRODUCERS or operation not in OPERATIONS:
            return False
        if not self._lock.acquire(blocking=False):
            return False
        try:
            now = self.clock()
            self._expire(now)
            key = (task, producer)
            field, _, times = self._fields.get(key, (None, None, {}))
            if operation in times and now-times[operation] < self.interval:
                return False
            if field is None:
                field = ActiveWaveField(clock=self.clock, ttl=self.ttl)
            seq = self._sequence+1
            if not field.ingest(operation, vector, sequence=seq, captured_at=now):
                return False
            self._sequence = seq
            times[operation] = now
            self._fields[key] = (field, now, times)
            self._fields.move_to_end(key)
            while len(self._fields) > self.max_fields:
                self._fields.popitem(last=False)
                self._evicted += 1
            return True
        finally:
            self._lock.release()

    @contextmanager
    def transient_concept(self, vector, *, task_id):
        """Reuse the existing damped field contract without publishing private
        vectors to retained fields, global snapshots or other tasks."""
        if not valid_task(task_id) or task_scope.get() != task_id:
            yield None
            return
        field = ActiveWaveField(clock=self.clock, ttl=self.ttl)
        try:
            if not field.ingest('bundling', vector, sequence=1, captured_at=self.clock()):
                yield None
            else:
                # Expose a revocable reader, not the underlying field.
                class Reader:
                    def context_vector(self):
                        if field is None or task_scope.get() != task_id:
                            return None
                        return field.context_vector()
                yield Reader()
        finally:
            field = None

    def producer_vectors(self, *, task_id):
        if not valid_task(task_id) or task_scope.get() not in (None, task_id):
            return {}
        with self._lock:
            self._expire(self.clock())
            parts = {producer: f.context_vector() for (task, producer), (f, _, _) in self._fields.items() if task == task_id}
        return {k:v for k,v in parts.items() if v is not None}

    def context_vector(self, *, task_id):
        parts = list(self.producer_vectors(task_id=task_id).values())
        if not parts or any(v.shape != parts[0].shape for v in parts):
            return None
        return np.sum(parts, axis=0) / len(PRODUCERS)

    def compare_temporal(self, *, task_id, query, candidates, frequency_hz):
        """HN04 shadow comparison on the current task, not a recall decision.
        Candidates must already be eligible under the caller's ordinary route.
        Four arms: query-only, static context, decay, decay plus phase.
        No raw vectors, task IDs, external I/O or authority in the receipt.
        """
        empty = lambda status: {"schema":"waves.hn04.v1","status":status,
                                "production_result_changed":False,"action_authorized":False}
        if not valid_task(task_id) or task_scope.get() != task_id:
            return empty("SCOPE_REQUIRED")
        try:
            q = ActiveWaveField._normalize
            # The ordinary field supplies the normalization contract.
            with self._lock:
                now = self.clock()
                self._expire(now)
                fields = [f for (t,_),(f,_,_) in self._fields.items() if t == task_id]
                if not fields:
                    return empty("EMPTY")
                unit = q(fields[0], query)
                if unit is None or not isinstance(candidates,(list,tuple)) or not 2 <= len(candidates) <= 16:
                    return empty("INVALID_CANDIDATES")
                vectors = [q(fields[0],v) for v in candidates]
                if any(v is None or v.shape != unit.shape for v in vectors):
                    return empty("INVALID_CANDIDATES")
                parts = [f.temporal_contexts(frequency_hz,now=now) for f in fields]
            parts = [p for p in parts if p is not None]
            if not parts:
                return empty("EMPTY")
            if any(p["static"].shape != unit.shape for p in parts):
                return empty("DIMENSION_MISMATCH")
            matrix = np.stack(vectors)
            base = np.real(matrix.conj() @ unit)
            scores = {"query_only":base}
            for arm in ("static","decay","phase"):
                context = np.sum([p[arm] for p in parts],axis=0)/len(PRODUCERS)
                # Keep absolute decay; renormalizing the context would hide it.
                scores[arm] = base + .15*np.real(matrix.conj() @ context)
            def describe(values):
                order = sorted(range(len(values)),key=lambda i:(-float(values[i]),i))
                top = order[0] if values[order[0]]-values[order[1]]>1e-6 else None
                return {"scores":[float(x) for x in values],"top_index":top}
            arms = {k:describe(v) for k,v in scores.items()}
            return {**empty("EXPERIMENTAL"),"candidate_count":len(vectors),
                    "producer_count":len(parts),"context_strength":.15,"arms":arms,
                    "phase_changes_top":arms["phase"]["top_index"]!=arms["decay"]["top_index"],
                    "semantic_identity_verified":False,"frequency_learned":False}
        except (ValueError,TypeError,OverflowError):
            return empty("INVALID_INPUT")

    def latest_projection(self):
        """One latest retained task only; no identifiers or full vectors leave the field."""
        from wave_multipolar import encode, probe
        with self._lock:
            self._expire(self.clock())
            if not self._fields:
                return {'status':'EMPTY'}
            task = next(reversed(self._fields))[0]
            parts = {producer:f.context_vector() for (t,producer),(f,_,_) in self._fields.items() if t == task}
        parts = {k:v for k,v in parts.items() if v is not None}
        if not parts or any(v.shape != next(iter(parts.values())).shape for v in parts.values()):
            return {'status':'EMPTY'}
        names = sorted(parts)
        out = {'status':'EXPERIMENTAL','scope':'latest_retained_task','producers':[
            {'producer':k,'rms':float(np.linalg.norm(parts[k]))} for k in names]}
        if len(names) >= 2:
            a = np.stack([parts[k] for k in names])
            coeff = encode(a)
            energy = np.sum(np.abs(coeff)**2,axis=1)
            total = float(energy.sum())
            out['harmonics'] = [{'mode':i,'energy_fraction':float(e/total) if total>0 else None} for i,e in enumerate(energy)]
            out['compression'] = probe(a,1)
        return out

    def snapshot(self):
        with self._lock:
            self._expire(self.clock())
            fields = list(self._fields.items())
            seq, evicted = self._sequence, self._evicted
        groups = {}
        for (_, producer), (field, _, _) in fields:
            s = field.snapshot(samples=1)
            if not s['channels']:
                continue
            row = groups.setdefault(producer, {'operations': 0, 'retained_bytes': 0, 'max_activation': 0.})
            row['operations'] += len(s['channels'])
            row['retained_bytes'] += s['retained_bytes']
            row['max_activation'] = max(row['max_activation'], *(c['activation'] for c in s['channels']))
        return {'schema':'waves.scoped.v1', 'status':'EXPERIMENTAL' if groups else 'EMPTY',
                'sequence':seq, 'evicted_fields':evicted, 'retained_fields':len(fields),
                'producers':groups, 'action_authorized':False}
