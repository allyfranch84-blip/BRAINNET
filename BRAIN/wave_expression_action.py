"""Passive separation of host expression, authorized worker and verification spans.

No queue, new thread, authority, content retention or claim of physical overlap.
"""
from asyncio import CancelledError
from functools import wraps
from time import monotonic
from wave_task_context import wave_context

_STREAM_SOURCES = frozenset(('MOACMemory', 'MOACVehicle', 'HTTPInferenceBackend'))
_STREAM_STATES = frozenset(('STREAMING', 'FINISHED', 'COMPLETED', 'ERROR', 'CANCEL_REQUESTED'))
_NON_WRITE = frozenset(('read', 'inspect', 'capture_screen', 'emergency_stop'))


def _emit(callback, source, status, started):
    try:
        if callback is not None:
            callback(source, status, started, monotonic())
    except Exception:
        pass


def _host_emit(owner, source, status, started, ended):
    from temporal_evidence import publish_temporal
    publish_temporal(owner, source, status, started, ended)


def expression_delivery(owner, name, detail, deliver):
    """Measure actual GUI dispatch attempt, not token generation or rendering."""
    if (name != 'aios:stream' or not isinstance(detail, dict)
            or not isinstance(detail.get('source'), str)
            or detail['source'] not in _STREAM_SOURCES
            or not isinstance(detail.get('state'), str)
            or detail['state'] not in _STREAM_STATES):
        return deliver()
    started = monotonic(); status = 'FAILED'
    try:
        result = deliver()
        status = 'COMPLETED'
        return result
    finally:
        _emit(lambda *args: _host_emit(owner, *args), 'host_expression', status, started)


def observe_authorized_worker(fn):
    """Measure existing worker envelope; authorization and lock remain in fn."""
    @wraps(fn)
    async def wrapped(self, item):
        with wave_context(getattr(item, "wave_context", None)):
            if item.action.lower() in _NON_WRITE:
                return await fn(self, item)
            started = monotonic(); status = 'FAILED'
            try:
                result = await fn(self, item)
                status = 'COMPLETED'
                return result
            except CancelledError:
                status = 'CANCELLED'
                raise
            finally:
                _emit(getattr(self, 'temporal_observer', None), 'host_action', status, started)
    return wrapped


def verification_call(owner, verify, *args, **kwargs):
    """Observe verifier's native worker interval; do not reinterpret its return."""
    started = monotonic(); status = 'FAILED'
    try:
        result = verify(*args, **kwargs)
        status = 'COMPLETED'
        return result
    finally:
        _emit(lambda *a: _host_emit(owner, *a), 'host_verification', status, started)
