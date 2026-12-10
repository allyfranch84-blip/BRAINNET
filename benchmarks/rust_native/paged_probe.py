"""Isolated numeric experiment; no production persistence or route selection."""
from threading import RLock
import numpy as np


def runs(mask):
    ids = np.flatnonzero(mask)
    if not len(ids):
        return ()
    cuts = np.flatnonzero(np.diff(ids) != 1) + 1
    return tuple((int(group[0]), int(group[-1]) + 1) for group in np.split(ids, cuts))


def span_search(matrix, query, spans):
    """C-order row slices are views; no advanced-indexed matrix copy."""
    ids, scores = [], []
    cq = np.conj(query)
    for start, stop in spans:
        score = np.real(matrix[start:stop] @ cq) / matrix.shape[1]
        keep = np.flatnonzero(score >= .70)
        ids.append(keep + start)
        scores.append(score[keep])
    return (np.concatenate(ids) if ids else np.empty(0, dtype=np.intp),
            np.concatenate(scores) if scores else np.empty(0, dtype=np.float32))


class PagedRows:
    """Owned copies of inserted rows, stable IDs, lazy pages; synthetic only."""
    def __init__(self, capacity, dim, page_size=64):
        if min(capacity, dim, page_size) < 1:
            raise ValueError('positive capacity, dimension and page size required')
        self.capacity, self.dim, self.page_size = capacity, dim, page_size
        self._pages = {}
        self._lock = RLock()

    def _location(self, slot):
        if not isinstance(slot, int) or not 0 <= slot < self.capacity:
            raise ValueError('invalid slot')
        return divmod(slot, self.page_size)

    def put(self, slot, row):
        p, offset = self._location(slot)
        if row.shape != (self.dim,) or row.dtype != np.complex64 or not np.isfinite(row).all():
            raise ValueError('invalid row')
        with self._lock:
            if p not in self._pages:
                length = min(self.page_size, self.capacity - p * self.page_size)
                self._pages[p] = (np.zeros((length, self.dim), dtype=np.complex64), np.zeros(length, dtype=bool))
            values, present = self._pages[p]
            values[offset] = row
            present[offset] = True

    def remove(self, slot):
        p, offset = self._location(slot)
        with self._lock:
            if p in self._pages:
                values, present = self._pages[p]
                values[offset] = 0
                present[offset] = False
                if not present.any():
                    del self._pages[p]

    @property
    def allocated_bytes(self):
        with self._lock:
            return sum(v.nbytes + m.nbytes for v,m in self._pages.values())

    def search(self, query, eligible):
        if query.shape != (self.dim,) or query.dtype != np.complex64 or not np.isfinite(query).all():
            raise ValueError('invalid query')
        if eligible.shape != (self.capacity,) or eligible.dtype != np.bool_:
            raise ValueError('invalid mask')
        # Caller must keep query/mask stable; all row mutations are serialized.
        with self._lock:
            ids, scores = [], []
            for p, (values, present) in sorted(self._pages.items()):
                base = p * self.page_size
                i, s = span_search(values, query, runs(present & eligible[base:base+len(present)]))
                ids.append(i + base)
                scores.append(s)
            return (np.concatenate(ids) if ids else np.empty(0, dtype=np.intp),
                    np.concatenate(scores) if scores else np.empty(0, dtype=np.float32))
