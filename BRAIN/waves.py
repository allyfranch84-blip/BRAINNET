"""Bounded, read-only FHRR observation and experimental multipolar primitives.
No background workers, persistence, actuator access, or inference.
"""
from collections import deque
from threading import Lock
from time import monotonic
from temporal_evidence import TemporalEvidence
from active_wave_field import ActiveWaveField
from wave_shadow_recall import ShadowRecall
from wave_scope import ScopedWaveField, producer_scope
from wave_attention import ShadowAttention
from wave_reconstruction import ShadowReconstruction
from wave_adaptive_codec import ShadowCompression
from wave_auxiliary_budget import WaveAuxiliaryBudget
from wave_present_recall import PresentRecall
import numpy as np

GROUPS = {
    "generation": "encoding", "binding": "association",
    "unbinding": "association", "bundling": "composition", "phase": "phase"
}

class WaveMonitor:
    def __init__(self, samples=96, interval=0.25, clock=monotonic):
        self._samples = max(1, min(128, int(samples)))
        self._interval = max(0.05, float(interval))
        self._clock = clock
        self._lock = Lock()
        self._channels = {}
        self._seq = 0
        self.timeline = WaveTimeline(clock=clock)
        self.temporal = TemporalEvidence(clock=clock)
        self.active = ActiveWaveField(clock=clock)
        self.shadow_recall = ShadowRecall(clock=clock)
        self.scoped = ScopedWaveField(clock=clock, interval=self._interval)
        self.attention = ShadowAttention(clock=clock)
        self.reconstruction = ShadowReconstruction(clock=clock)
        self.compression = ShadowCompression(clock=clock)
        self.auxiliary = WaveAuxiliaryBudget(clock=clock)
        self.present_recall = PresentRecall(clock=clock)

    def observe(self, operation, vector):
        # Instrumentation never changes the output or blocks a competing producer.
        if operation not in GROUPS or not self._lock.acquire(blocking=False):
            return vector
        try:
            now = self._clock()
            self.scoped.observe(operation, vector)
            previous = self._channels.get(operation)
            if previous and now - previous["captured_at"] < self._interval:
                return vector
            a = np.asarray(vector)
            if a.ndim != 1 or not a.size:
                return vector
            indices = np.linspace(0, a.size - 1, min(a.size, self._samples), dtype=int)
            sample = a[indices]
            if not np.all(np.isfinite(sample)):
                return vector
            self._seq += 1
            self._channels[operation] = {
                "id": operation, "group": GROUPS[operation],
                "producer": producer_scope.get(),
                "captured_at": now, "sequence": self._seq, "dimensions": int(a.size),
                "indices": indices.tolist(),
                "real": sample.real.astype(float).tolist(),
                "imag": sample.imag.astype(float).tolist(),
            }
            # Reuse the existing sampling budget; retain complete vectors only in RAM.
            self.active.ingest(operation, a, sequence=self._seq, captured_at=now)
        except Exception:
            # Observability must not break cognition.
            pass
        finally:
            self._lock.release()
        return vector

    def observe_visual(self, vector, captured_at):
        """Admit visual evidence to the global composite, never to task-scoped recall."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if not self.active.ingest('visual_peripheral',vector,sequence=self._seq+1,captured_at=captured_at):
                return False
            self._seq+=1
            return True
        finally:
            self._lock.release()

    def multipolar_probe(self, *, task_id, modes=None):
        """Explicit diagnostic only; use task-isolated producer composites."""
        from wave_multipolar import probe
        try:
            parts = self.scoped.producer_vectors(task_id=task_id)
            if len(parts) < 2:
                return {"schema":"waves.multipolar.v1", "status":"INSUFFICIENT", "action_authorized":False}
            # Stable order is essential: truncation depends on channel ordering.
            receipt = probe(np.stack([parts[k] for k in sorted(parts)]), modes)
            receipt["producers"] = sorted(parts)
            return receipt
        except Exception:
            return {"schema":"waves.multipolar.v1", "status":"UNAVAILABLE", "action_authorized":False}

    def snapshot(self):
        with self._lock:
            now = self._clock()
            channels = [{**v, "age_ms": max(0, (now-v["captured_at"])*1000)}
                        for v in self._channels.values()]
        active=self.active.snapshot(samples=self._samples)
        return {"ok": True, "schema": "waves.v1", "status": "OBSERVED" if channels or active['channels'] else "EMPTY",
                "source": "kernel.vsa", "clock": "monotonic", "axis": "dimension_index",
                "channels": channels, "timeline": self.timeline.snapshot(),
                "temporal": self.temporal.snapshot(), "active": active,
                "shadow_recall": self.shadow_recall.snapshot(), "scoped": self.scoped.snapshot(), "attention": self.attention.snapshot(), "scoped_projection": self.scoped.latest_projection(), "reconstruction": self.reconstruction.snapshot(), "adaptive_codec": self.compression.snapshot(), "auxiliary_budget": self.auxiliary.snapshot(), "present_recall": self.present_recall.snapshot()}

def harmonic_encode(components):
    """Lossless in exact arithmetic; real multipolar channels, final axis."""
    a = np.asarray(components, dtype=np.float64)
    if a.ndim < 1 or a.shape[-1] < 2 or not np.all(np.isfinite(a)):
        raise ValueError("invalid multipolar components")
    return np.fft.rfft(a, axis=-1)

def harmonic_decode(coefficients, polarities):
    c = np.asarray(coefficients, dtype=np.complex128)
    if type(polarities) is not int or polarities < 2 or c.ndim < 1 or c.shape[-1] != polarities//2+1 or not np.all(np.isfinite(c)):
        raise ValueError("invalid harmonic representation")
    return np.fft.irfft(c, n=polarities, axis=-1)

def evolve_phasors(initial, frequency_hz, elapsed_s):
    """Experimental analytic evolution; does not change the existing FHRR engine."""
    z = np.asarray(initial, dtype=np.complex128)
    f = np.asarray(frequency_hz, dtype=np.float64)
    t = float(elapsed_s)
    if not np.all(np.isfinite(z)) or not np.all(np.isfinite(f)) or not np.isfinite(t):
        raise ValueError("nonfinite wave")
    return z * np.exp(2j*np.pi*f*t)

# Event clock is receipt/processing time, NOT a sensor acquisition timestamp.
# Fixed categories only; never retain task IDs, text, model prompts or raw payloads.
_EVENT_RULES = {
    "aios:task": ("task", "phase", frozenset(("PROCESSING","FINISHED","ERROR","PENDING","INCOMPLETE","WAITING_AUTHORIZATION","CANCEL_REQUESTED"))),
    "aios:reasoning": ("reasoning", "kind", frozenset(("task_started","task_finished","model_selected","inference_completed","inference_error"))),
    "aios:voice_state": ("audio_lifecycle", "state", frozenset(("STARTING","LISTENING","STOPPING","STOPPED","ERROR","FAILED"))),
}
_STREAM_SOURCES = {"MOACMemory": "memory_expression", "MOACVehicle": "procedural_expression",
                   "HTTPInferenceBackend": "model_expression"}

class WaveTimeline:
    """Small bounded event timeline; not an oscillator or raw sensory signal."""
    def __init__(self, clock=monotonic, capacity=256):
        self._clock = clock
        self._events = deque(maxlen=max(1, min(256, int(capacity))))
        self._lock = Lock()
        self._sequence = 0

    def record(self, group, kind, *, started_at=None):
        if not self._lock.acquire(blocking=False):
            return
        try:
            now = self._clock()
            self._sequence += 1
            event = {"group": group, "kind": kind, "sequence": self._sequence,
                     "received_at": now}
            if started_at is not None and np.isfinite(started_at) and started_at <= now:
                event["duration_ms"] = (now-started_at)*1000
            self._events.append(event)
        finally:
            self._lock.release()

    def bridge_event(self, name, detail):
        if not isinstance(detail, dict):
            return
        rule = _EVENT_RULES.get(name)
        if rule:
            group, field, allowed = rule
            kind = detail.get(field)
            if isinstance(kind, str) and kind in allowed:
                self.record(group, kind)
        elif name == "aios:stream":
            source = detail.get("source")
            group = _STREAM_SOURCES.get(source) if isinstance(source, str) else None
            state = detail.get("state")
            if group and isinstance(state, str) and state in ("STREAMING","FINISHED","COMPLETED","ERROR","CANCEL_REQUESTED"):
                self.record(group, state)

    def snapshot(self):
        with self._lock:
            now = self._clock()
            return {"clock": "monotonic_receipt", "window_ms": 30000,
                    "events": [{**e, "age_ms": max(0, (now-e["received_at"])*1000)}
                               for e in self._events if 0 <= now-e["received_at"] <= 30],
                    "sequence": self._sequence}
