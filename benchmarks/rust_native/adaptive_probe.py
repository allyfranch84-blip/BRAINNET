"""RUST-001 cycle 3: isolated, reference-preserving adaptive candidate search.
Inputs must remain stable for the entire call (owner lock, including aliases).
No persistence, native activation, long-lived cache, or production contracts.
"""
from dataclasses import dataclass
import time
import numpy as np


@dataclass(frozen=True)
class Profile:
    signature: tuple[int, int, int, int]
    dense_ms: float
    span_ms: float
    compact_ms: float

    def __post_init__(self):
        if any(not np.isfinite(x) or x < 0 for x in (self.dense_ms, self.span_ms, self.compact_ms)):
            raise ValueError('invalid calibration')


def validate(matrix, query, mask):
    if (not all(isinstance(x, np.ndarray) for x in (matrix, query, mask))
            or matrix.ndim != 2 or matrix.shape[1] < 1
            or matrix.dtype != np.complex64 or query.dtype != np.complex64
            or mask.dtype != np.bool_ or query.shape != (matrix.shape[1],)
            or mask.shape != (matrix.shape[0],)):
        raise ValueError('invalid shape or dtype')


def intervals(ids):
    if not len(ids):
        return ()
    starts = np.r_[0, np.flatnonzero(np.diff(ids) != 1) + 1]
    ends = np.r_[starts[1:] - 1, len(ids) - 1]
    return tuple(zip(ids[starts].tolist(), (ids[ends] + 1).tolist()))


def describe(matrix, mask):
    ids = np.flatnonzero(mask)
    spans = intervals(ids)
    return (matrix.shape[0], matrix.shape[1], len(ids), len(spans)), ids, spans


def dense(matrix, query, mask):
    scores = np.real(np.dot(matrix, np.conj(query))) / matrix.shape[1]
    scores[~mask] = -1.0
    ids = np.flatnonzero(scores >= .70)
    return ids, scores[ids]


def alternative(method, matrix, query, ids, spans):
    if method == 'compact':
        scores = np.real(matrix[ids] @ np.conj(query)) / matrix.shape[1]
        keep = np.flatnonzero(scores >= .70)
        return ids[keep], scores[keep]
    if method != 'spans':
        raise ValueError('unknown alternative')
    cq = np.conj(query)
    output_ids, output_scores = [], []
    for start, stop in spans:
        scores = np.real(matrix[start:stop] @ cq) / matrix.shape[1]
        keep = np.flatnonzero(scores >= .70)
        output_ids.append(keep + start)
        output_scores.append(scores[keep])
    return (np.concatenate(output_ids) if output_ids else np.empty(0, dtype=np.intp),
            np.concatenate(output_scores) if output_scores else np.empty(0, dtype=np.float32))


def choose(signature, profile, *, max_copy_bytes, max_extra_ms):
    """Budget applies to optional shadow work, not total memory or a hard deadline."""
    if (type(max_copy_bytes) is not int or max_copy_bytes < 0
            or not np.isfinite(max_extra_ms) or max_extra_ms < 0):
        raise ValueError('invalid budget')
    if profile is None or profile.signature != signature:
        return 'dense', 'uncalibrated'
    _, dim, count, _ = signature
    # Lower bound on copied payload; not a hard process RSS limit.
    copy_bytes = count * (8 * dim + np.dtype(np.intp).itemsize)
    options = [(profile.span_ms, 'spans')]
    if copy_bytes <= max_copy_bytes:
        options.append((profile.compact_ms, 'compact'))
    # Require margin over baseline to avoid noisy backend switching.
    options = [(cost, name) for cost, name in options
               if cost <= max_extra_ms and cost <= profile.dense_ms * .85
               and profile.dense_ms - cost >= .05]
    if not options:
        return 'dense', 'no_budgeted_gain'
    return min(options)[1], 'calibrated_estimate'


def shadow(matrix, query, mask, profiles, *, max_copy_bytes=0, max_extra_ms=0.):
    """Returns exact reference outputs even if alternative diverges; no promotion."""
    validate(matrix, query, mask)
    start = time.perf_counter_ns()
    signature, ids, spans = describe(matrix, mask)
    method, reason = choose(signature, profiles.get(signature),
                            max_copy_bytes=max_copy_bytes, max_extra_ms=max_extra_ms)
    selection_ms = (time.perf_counter_ns() - start) / 1e6
    start = time.perf_counter_ns()
    ref_ids, ref_scores = dense(matrix, query, mask)
    ref_ms = (time.perf_counter_ns() - start) / 1e6
    alt_ms, match = 0., None
    if method != 'dense':
        start = time.perf_counter_ns()
        alt_ids, alt_scores = alternative(method, matrix, query, ids, spans)
        alt_ms = (time.perf_counter_ns() - start) / 1e6
        match = bool(np.array_equal(alt_ids, ref_ids) and
                     np.allclose(alt_scores, ref_scores, rtol=1e-5, atol=1e-6))
    return ref_ids, ref_scores, {'selected': method, 'reason': reason,
                                'signature': signature, 'match': match,
                                'selection_ms': selection_ms, 'reference_ms': ref_ms,
                                'alternative_ms': alt_ms}


def calibrate(matrix, query, mask, repeats=12, seed=17):
    """Offline calibration includes per-query metadata and snapshot construction."""
    validate(matrix, query, mask)
    if type(repeats) is not int or repeats < 1:
        raise ValueError('invalid repeats')
    sig, _, _ = describe(matrix, mask)
    rng = np.random.default_rng(seed)
    samples = {k: [] for k in ('dense', 'spans', 'compact')}
    for _ in range(repeats):
        for method in rng.permutation(list(samples)):
            start = time.perf_counter_ns()
            if method == 'dense':
                dense(matrix, query, mask)
            else:
                _, ids, spans = describe(matrix, mask)
                alternative(method, matrix, query, ids, spans)
            samples[method].append((time.perf_counter_ns() - start) / 1e6)
    return Profile(sig, *(float(np.median(samples[k])) for k in samples))
