"""Bounded temporal evidence exchange, sharing the kernel's monotonic clock.
Metadata only: no pixels, audio, text, task identifiers, permissions or persistence.
"""
from collections import deque
from functools import wraps
from math import ceil, isfinite
from threading import Lock
from time import monotonic
from wave_task_context import SCOPED_SOURCES, current_wave_context, summarize_scoped

SOURCES = {
    "spatial": ("HOST_ACQUISITION", 0.6),
    "windows": ("HOST_ACQUISITION", 2.0),
    "uia": ("HOST_ACQUISITION", 4.0),
    "visual_roi": ("HOST_ROI_INTERVAL", 2.0),
    "visual_peripheral": ("HOST_PERIPHERAL_FRAME_INTERVAL", 4.0),
    "microphone": ("HOST_LISTEN_INTERVAL", 30.0),
    "audio_output": ("HOST_POLL_READ_INTERVAL", 2.0),
    "motor": ("HOST_COMMAND_INTERVAL", 5.0),
    "host_command": ("HOST_COMMAND_ENVELOPE", 5.0),
    "host_inference": ("HOST_INFERENCE_INTERVAL", 5.0),
    "host_expression": ("HOST_GUI_DISPATCH_INTERVAL", 5.0),
    "host_action": ("HOST_AUTHORIZED_WORKER_ENVELOPE", 5.0),
    "host_verification": ("HOST_VERIFIER_WORKER_INTERVAL", 5.0),
    "moac": ("HOST_RECALL_INTERVAL", 5.0),
    "situation": ("HOST_MEMORY_INTERVAL", 5.0),
    "hmem_recall": ("HOST_RECALL_INTERVAL", 5.0),
    "hmem_record": ("HOST_MEMORY_INTERVAL", 5.0),
    "pdag_recall": ("HOST_RECALL_INTERVAL", 5.0),
    "pdag_update": ("HOST_MEMORY_INTERVAL", 5.0),
}
STATES = frozenset(("OBSERVED", "PARTIAL", "UNAVAILABLE", "CONTEXT_CHANGED",
    "FOCUS_TRANSITION", "NO_EXTERNAL_FOREGROUND", "BASELINE", "CHANGED", "STABLE",
    "CAPTURED", "COMPLETED", "TIMED_OUT", "FAILED", "DROPPED", "EMPTY", "RECORDED", "CANCELLED"))
GOOD_VISUAL = frozenset(("BASELINE", "CHANGED", "STABLE"))
GOOD_AUDIO = {"microphone": "CAPTURED", "audio_output": "OBSERVED"}
LOSS_CAPACITY = 128
REJECTION_REASONS = ("invalid", "expired", "out_of_order", "equal_end")

def _number(x):
    return type(x) in (int, float) and isfinite(x)

METRIC_BOUNDS = {
    "visual_peripheral": {"activation":(0,1),"changed_fraction":(0,1),"target_fps":(0,6)},
    "visual_roi": {"changed_fraction": (0, 1), "mean_delta": (0, 255)},
    "audio_output": {"rms": (0, 1), "peak": (0, 1), "clipped_fraction": (0, 1)},
}

def safe_metrics(source, status, metrics):
    if not isinstance(metrics, dict):
        return {}
    if not ((source == "visual_peripheral" and status in GOOD_VISUAL)
            or (source == "visual_roi" and status in ("CHANGED", "STABLE"))
            or (source == "audio_output" and status == "OBSERVED")):
        return {}
    return {k: float(metrics[k]) for k, (lo, hi) in METRIC_BOUNDS.get(source, {}).items()
            if k in metrics and _number(metrics[k]) and lo <= metrics[k] <= hi}

def interval_gap(a, b):
    """Distance between two host intervals, zero for overlap."""
    return max(0.0, a["started"]-b["ended"], b["started"]-a["ended"])

class TemporalEvidence:
    def __init__(self, *, clock=monotonic, capacity=32, window=30.0):
        self.clock = clock
        self.window = max(1.0, min(60.0, float(window)))
        self._lock = Lock()
        self._history = {k: deque(maxlen=max(1,min(128,int(capacity)))) for k in SOURCES}
        self._accepted = dict.fromkeys(SOURCES, 0)
        self._rejected = dict.fromkeys(SOURCES, 0)
        self._evicted = dict.fromkeys(SOURCES, 0)
        self._sequence = 0
        self._rejection_reasons = {k: dict.fromkeys(REJECTION_REASONS, 0) for k in SOURCES}
        self._evicted_recent = dict.fromkeys(SOURCES, 0)
        # Bounded, best-effort drop journal. deque.append is thread-safe on
        # CPython; no additional application lock or payload on the hot path.
        self._contention = {k: deque(maxlen=LOSS_CAPACITY) for k in SOURCES}

    def publish(self, source, status, started, ended, *, metrics=None, terminal=False):
        if not isinstance(source,str) or source not in SOURCES:
            return False
        # Peripheral lifecycle control is distinct from the droppable hot
        # sampling path. Serialize its terminal invalidation with snapshots.
        # The stream owner serializes stop/restart; never wait on capture here.
        if type(terminal) is not bool or (terminal and
                (source!='visual_peripheral' or status not in ('CANCELLED','CONTEXT_CHANGED','UNAVAILABLE'))):
            return False
        if not self._lock.acquire(blocking=terminal):
            self._contention[source].append(self.clock())
            return False  # never wait for the evidence lock
        try:
            now = self.clock()
            if (not isinstance(status,str) or status not in STATES
                    or not _number(started) or not _number(ended)
                    or not 0 <= started <= ended <= now):
                self._rejected[source] += 1
                self._rejection_reasons[source]["invalid"] += 1
                return False
            if now-ended > self.window:
                self._rejected[source] += 1
                self._rejection_reasons[source]["expired"] += 1
                return False
            q = self._history[source]
            if q and (ended < q[-1]["ended"] or (ended == q[-1]["ended"] and not terminal)):
                self._rejected[source] += 1
                reason = "equal_end" if ended == q[-1]["ended"] else "out_of_order"
                self._rejection_reasons[source][reason] += 1
                return False
            self._sequence += 1
            if len(q) == q.maxlen:
                self._evicted[source] += 1
                if now-q[0]["ended"] <= self.window:
                    self._evicted_recent[source] += 1
            self._accepted[source] += 1
            q.append({"source":source, "status":status, "started":started,
                      "ended":ended, "received_at":now, "sequence":self._sequence,
                      "timing_basis":SOURCES[source][0],
                      "metrics":safe_metrics(source,status,metrics),
                      "_wave_context":current_wave_context() if source in SCOPED_SOURCES else None})
            return True
        finally:
            self._lock.release()

    def perceptual_hint(self):
        """Small read-only host receipt projection for existing deliberation.

        No sensor capture, full history, payload, IDs, application identity
        or inferred audio/visual semantic relationship. Nonblocking read.
        A fresh receipt is a historical observation, not current permission.
        """
        result={'status':'UNAVAILABLE','channels':{},
                'historical_receipts_only':True,'requires_fresh_grounding':True,
                'same_source_verified':False,'semantic_verified':False,
                'action_authorized':False}
        if not self._lock.acquire(blocking=False):
            return {**result,'status':'BUSY'}
        try:
            now=self.clock()
            for source in ('visual_peripheral','visual_roi','microphone','audio_output'):
                q=self._history[source]
                row=q[-1] if q else None
                age=now-row['ended'] if row is not None else None
                if age is None or not 0<=age<=min(self.window,SOURCES[source][1]):
                    result['channels'][source]={'status':'STALE' if row is not None else 'UNAVAILABLE'}
                else:
                    result['channels'][source]={'status':row['status'],'age_ms':round(age*1000)}
            result['status']='RECEIPTS_ONLY' if any('age_ms' in v for v in result['channels'].values()) else 'UNAVAILABLE'
            return result
        finally:
            self._lock.release()

    def snapshot(self, *, tolerance_ms=120):
        tolerance = max(0.0,min(500.0,float(tolerance_ms))) / 1000
        with self._lock:
            now = self.clock()
            history = {k:[dict(e) for e in q if 0 <= now-e["ended"] <= self.window]
                       for k,q in self._history.items()}
            counts = {k:{"accepted":self._accepted[k], "rejected":self._rejected[k],
                         "evicted":self._evicted[k]} for k in SOURCES}
            seq = self._sequence
            reasons = {k: dict(v) for k,v in self._rejection_reasons.items()}
            recent_evictions = dict(self._evicted_recent)
            contention = {k: q.copy() for k,q in self._contention.items()}
        # This journal is not atomic with receipt history. Saturation means
        # the lower bound may hide additional drops; zero does not prove completeness.
        loss = {}
        for source, events in history.items():
            drops = sum(0 <= now-t <= self.window for t in contention[source])
            delays = sorted((e["received_at"]-e["ended"])*1000 for e in events)
            loss[source] = {
                "contention_window_lower_bound": drops,
                "contention_buffer_at_capacity": len(contention[source]) == LOSS_CAPACITY,
                "rejected_lifetime_by_reason": reasons[source],
                "evicted_while_recent_lifetime": recent_evictions[source],
                "retained_delivery_samples": len(delays),
                "retained_delivery_p95_ms": delays[ceil(.95*len(delays))-1] if delays else None,
                "retained_delivery_max_ms": delays[-1] if delays else None,
            }
        channels = {}
        for source, events in history.items():
            if not events:
                channels[source] = {"status":"UNAVAILABLE", **counts[source]}
                continue
            e = events[-1]
            age = now-e["ended"]
            channels[source] = {**{k:v for k,v in e.items() if k != "_wave_context"}, "metrics":dict(e["metrics"]), **counts[source], "age_ms":age*1000,
                "duration_ms":(e["ended"]-e["started"])*1000,
                "delivery_ms":(e["received_at"]-e["ended"])*1000,
                "fresh":age <= SOURCES[source][1],
                "status":e["status"] if age <= SOURCES[source][1] else "STALE"}
        pairs = []
        v = channels["visual_roi"]
        if v["status"] in GOOD_VISUAL and v.get("fresh"):
            for source, expected in GOOD_AUDIO.items():
                # Latest receipt must still be eligible; do not revive stale/failed evidence.
                a = channels[source]
                if a["status"] != expected or not a.get("fresh"):
                    continue
                gap = interval_gap(v,a)
                if gap <= tolerance:
                    pairs.append({"visual_sequence":v["sequence"], "audio_sequence":a["sequence"],
                        "audio_source":source,"gap_ms":gap*1000,
                        "end_offset_ms":(a["ended"]-v["ended"])*1000,
                        "status":"HOST_WINDOWS_OVERLAP" if gap == 0 else "HOST_WINDOWS_NEAR",
                        "device_sync_verified":False, "causality_verified":False})
        from wave_concurrency import summarize_intervals, perception_during_inference
        return {"schema":"waves.temporal.v1", "concurrency":summarize_intervals(history, now, self.window),
                "task_correlation":summarize_scoped(history, now, self.window),
                "receipt_quality":{"schema":"waves.receipt_quality.v1", "window_ms":self.window*1000,
                    "contention_capacity_per_source":LOSS_CAPACITY, "atomic_snapshot":False,
                    "complete_history_verified":False, "channels":loss},
                "perceptual_continuity":perception_during_inference(history, now, self.window),"clock":"monotonic_session","sequence":seq,
                "channels":channels,"candidates":pairs,"tolerance_ms":tolerance*1000,
                "history":{k:[{"status":e["status"],"age_ms":(now-e["ended"])*1000,
                               "sequence":e["sequence"], "metrics":dict(e["metrics"])}
                              for e in events] for k,events in history.items()},
                "action_authorized":False}

def publish_temporal(owner, source, status, started, ended, *, metrics=None):
    """Best-effort wiring for existing producers, including isolated test doubles."""
    try:
        monitor = getattr(getattr(owner,"vsa",None),"wave_monitor",None)
        if monitor is not None:
            if metrics is None:
                return monitor.temporal.publish(source,status,started,ended)
            return monitor.temporal.publish(source,status,started,ended,metrics=metrics)
    except Exception:
        pass
    return False

def observe_memory(source, *, result_kind="recall", callback=False):
    """Observe completed existing operations without changing result or exception.

    callback=True uses the host-installed observer; otherwise use owner's VSA.
    No content or arguments are sent to telemetry.
    """
    def decorate(fn):
        @wraps(fn)
        def wrapped(self, *args, **kwargs):
            started = monotonic()
            try:
                result = fn(self, *args, **kwargs)
            except Exception:
                emit_for(self, "FAILED", started)
                raise
            else:
                if result_kind == "record":
                    status = "RECORDED"
                elif result_kind == "update":
                    status = "COMPLETED"  # not a durable commit or goal verification
                else:
                    status = "OBSERVED" if result else "EMPTY"
                emit_for(self, status, started)
                return result

        def emit_for(owner, status, started):
            try:
                ended = monotonic()
                if callback:
                    observer = getattr(owner, "temporal_observer", None)
                    if observer is not None:
                        observer(source, status, started, ended)
                else:
                    publish_temporal(owner, source, status, started, ended)
            except Exception:
                pass

        # Keep the emitter local to the call; no shared mutable execution state.
        return wrapped
    return decorate
