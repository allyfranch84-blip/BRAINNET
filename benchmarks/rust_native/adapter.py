"""Experimental candidates only. Caller must hold a common lock against all writers."""
import importlib
import numpy as np


def dense(matrix, query, eligible):
    scores = np.real(matrix @ np.conj(query)) / matrix.shape[1]
    scores[~eligible] = -1.0
    ids = np.flatnonzero(scores >= 0.70)
    return ids, scores[ids]


def compact_prepare(matrix, eligible):
    ids = np.flatnonzero(eligible)
    return ids, np.ascontiguousarray(matrix[ids])


def compact_search(prepared, query):
    ids, rows = prepared
    scores = np.real(rows @ np.conj(query)) / rows.shape[1]
    keep = np.flatnonzero(scores >= 0.70)
    return ids[keep], scores[keep]


def candidates(matrix, query, eligible, *, mode="python"):
    """Return (ids, scores, backend). No authority, sampling or route selection.

    Native is opt-in, not a production path. No input mutation (including aliases)
    while this function runs. A read-only ndarray flag is not sufficient isolation.
    Shadow always returns the reference, recording discrepancies in backend.
    """
    if mode not in ("python", "native", "shadow"):
        raise ValueError("unknown mode")
    if (not all(isinstance(a, np.ndarray) for a in (matrix, query, eligible))
            or matrix.ndim != 2 or not 1 <= matrix.shape[1] <= 10000
            or matrix.dtype != np.complex64 or query.dtype != np.complex64
            or eligible.dtype != np.bool_ or query.shape != (matrix.shape[1],)
            or eligible.shape != (matrix.shape[0],)):
        raise ValueError("invalid shape or dtype")
    def fallback(reason):
        return (*dense(matrix, query, eligible), reason)
    if mode == "python":
        return fallback("numpy")
    if not all(a.flags.c_contiguous and a.flags.aligned for a in (matrix, query, eligible)):
        return fallback("numpy_layout")
    try:
        native = importlib.import_module("brainnet_native_experiment")
    except (ImportError, OSError):
        return fallback("numpy_unavailable")
    except MemoryError:
        raise
    except Exception:
        return fallback("numpy_import_error")
    try:
        ids, scores, reason = _native_result(native, matrix, query, eligible)
    except MemoryError:
        raise
    except Exception:
        return fallback("numpy_native_error")
    if reason:
        return fallback(reason)
    if mode == "shadow":
        ref_ids, ref_scores = dense(matrix, query, eligible)
        match = np.array_equal(ids, ref_ids) and np.allclose(scores, ref_scores, rtol=1e-5, atol=1e-6)
        return ref_ids, ref_scores, "shadow_match" if match else "shadow_mismatch"
    return ids, scores, "rust"


def _native_result(native, matrix, query, eligible):
    if getattr(native, "API_VERSION", None) != 1:
        return None, None, "numpy_version"
    ids, scores, uncertain = native.masked_candidates(matrix, query, eligible)
    if type(uncertain) is not bool:
        return None, None, "numpy_invalid_receipt"
    if uncertain:
        return None, None, "numpy_uncertain"
    ids, scores = np.asarray(ids), np.asarray(scores)
    if (ids.ndim != 1 or scores.ndim != 1 or len(ids) != len(scores)
            or len(ids) > len(eligible)
            or (len(ids) and ids.dtype.kind not in "iu")
            or scores.dtype.kind not in "fiu"
            or np.any(ids < 0) or np.any(ids >= len(eligible))
            or np.any(ids[1:] <= ids[:-1])
            or not np.isfinite(scores).all()
            or np.any(scores < np.float32(0.70))):
        return None, None, "numpy_invalid_receipt"
    ids, scores = ids.astype(np.intp, copy=False), scores.astype(np.float32, copy=False)
    if not eligible[ids].all() or not np.isfinite(scores).all():
        return None, None, "numpy_invalid_receipt"
    return ids, scores, None
