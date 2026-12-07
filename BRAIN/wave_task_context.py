"""Volatile host-only correlation; never an authorization or persistent identity."""
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps


class _Context:
    __slots__ = ()


_current = ContextVar('waves_temporal_context', default=None)
SCOPED_SOURCES = frozenset(('host_command', 'host_inference', 'host_expression',
    'host_action', 'host_verification', 'motor', 'moac', 'situation',
    'hmem_recall', 'hmem_record', 'pdag_recall', 'pdag_update'))


def current_wave_context():
    return _current.get()


@contextmanager
def wave_context(value):
    marker = _current.set(value if type(value) is _Context else None)
    try:
        yield
    finally:
        _current.reset(marker)


def wave_task(fn):
    """A new host command/candidate has its own correlation context."""
    @wraps(fn)
    def wrapped(*args, **kwargs):
        with wave_context(_Context()):
            return fn(*args, **kwargs)
    return wrapped


def bind_wave_context(fn):
    """Capture only diagnostic context, not authorization or other ContextVars."""
    captured = current_wave_context()
    @wraps(fn)
    def wrapped(*args, **kwargs):
        with wave_context(captured):
            return fn(*args, **kwargs)
    return wrapped


def summarize_scoped(history, now, window):
    """Aggregate same-context host intervals, without exposing context keys."""
    from wave_concurrency import GROUPS, summarize_intervals
    contexts = defaultdict(lambda: defaultdict(list))
    scoped = unscoped = 0
    for source, rows in history.items():
        for row in rows:
            context = row.get('_wave_context')
            if source in SCOPED_SOURCES and type(context) is _Context:
                contexts[context][source].append(row)
                scoped += 1
            else:
                unscoped += 1
    pairs = {}
    overlap_contexts = 0
    for rows in contexts.values():
        if sum(any(s in rows for s in sources) for sources in GROUPS.values()) < 2:
            continue
        summary = summarize_intervals(rows, now, window)
        overlap_contexts += bool(summary['pairs'])
        for p in summary['pairs']:
            key = (p['a'], p['b'])
            count, duration = pairs.get(key, (0, 0.))
            pairs[key] = (count + 1, duration + p['overlap_ms'])
    return {'schema': 'waves.task_correlation.v1',
            'status': 'RECORDED' if scoped else 'NO_SCOPED_RECEIPTS',
            'contexts': len(contexts), 'overlap_contexts': overlap_contexts,
            'scoped_receipts': scoped, 'unscoped_receipts': unscoped,
            'pairs': [{'a': a, 'b': b, 'contexts': n, 'sum_overlap_ms': ms}
                      for (a, b), (n, ms) in sorted(pairs.items())],
            'retained_attempts_only': True, 'sensor_attribution_verified': False,
            'semantic_coherence_verified': False, 'action_authorized': False,
            'goal_effect_verified': False}
