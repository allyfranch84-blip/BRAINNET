"""Bounded temporal ROI sampling; no workers, models, persistence or motor input."""
import math
import time


def _rect(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 4
            or any(type(v) is not int for v in value)):
        return None
    a, b, c, d = value
    return (a, b, c, d) if a < c and b < d else None


class TemporalRegion:
    """One RAM-only 32x32 grayscale baseline; caller serializes sampling."""
    def __init__(self, *, clock=time.monotonic):
        self.clock = clock
        self._baseline = None
        self._last_attempt = None

    def clear(self):
        self._baseline = None

    def sample(self, *, app, roi, context, capture, process_started, authorized=False):
        def receipt(status, *, capture_performed=False, **extra):
            return {'schema': 'brainnet.visual.temporal.v1', 'status': status,
                    'action_authorized': False, 'requires_revalidation': True,
                    'llm_calls': 0, 'capture_performed': capture_performed, **extra}

        if authorized is not True:
            self.clear()
            return receipt('AUTHORIZATION_REQUIRED')
        roi = _rect(roi)
        if not isinstance(app, dict) or roi is None:
            self.clear()
            return receipt('INVALID_TARGET')
        hwnd, pid, birth = (app.get(k) for k in ('hwnd', 'pid', 'process_started'))
        bounds = _rect(app.get('window_rect'))
        a, b, c, d = roi
        if (type(hwnd) is not int or hwnd <= 0 or type(pid) is not int or pid <= 0
                or type(birth) not in (int, float) or not math.isfinite(birth) or birth <= 0
                or bounds is None or not (bounds[0] <= a < c <= bounds[2]
                                           and bounds[1] <= b < d <= bounds[3])
                or (c-a)*(d-b) > 307200):
            self.clear()
            return receipt('INVALID_TARGET')
        key = (hwnd, pid, birth, bounds, roi)
        if self._baseline is not None and self._baseline[0] != key:
            self.clear()
        if not all(callable(f) for f in (context, capture, process_started)):
            self.clear()
            return receipt('UNAVAILABLE')

        def current():
            try:
                ctx = context() or {}
                return (ctx.get('hwnd') == hwnd and ctx.get('pid') == pid
                        and _rect(ctx.get('window_rect')) == bounds
                        and process_started(pid) == birth)
            except Exception:
                return False

        now = self.clock()
        if self._last_attempt is not None and now-self._last_attempt < .2:
            return receipt('RATE_LIMITED')
        self._last_attempt = now
        if not current():
            self.clear()
            return receipt('CONTEXT_CHANGED')
        try:
            img = capture(roi)
            if img.size != (c-a, d-b):
                raise ValueError('ROI_SIZE_MISMATCH')
            cells = img.convert('L').resize((32, 32)).tobytes()
            if len(cells) != 1024:
                raise ValueError('INVALID_SAMPLE')
        except Exception:
            self.clear()
            return receipt('CAPTURE_UNAVAILABLE')
        if not current():
            self.clear()
            return receipt('CONTEXT_CHANGED', capture_performed=True)
        ended = self.clock()
        prior = self._baseline
        self._baseline = (key, ended, cells)
        details = {'capture_performed': True, 'capture_pixels': (c-a)*(d-b),
                   'observed_at': ended, 'clock': 'monotonic_session',
                   'roi': roi, 'grid_size': (32, 32)}
        if prior is None or not 0 < ended-prior[1] <= 2.0:
            return receipt('BASELINE', **details)
        delta = [abs(x-y) for x, y in zip(cells, prior[2])]
        changed = [i for i, v in enumerate(delta) if v >= 16]
        box = None
        if changed:
            xs, ys = [i % 32 for i in changed], [i // 32 for i in changed]
            box = (min(xs), min(ys), max(xs)+1, max(ys)+1)
        return receipt('CHANGED' if changed else 'STABLE', **details,
                       interval_ms=round((ended-prior[1])*1000, 2),
                       changed_fraction=len(changed)/1024,
                       mean_delta=round(sum(delta)/1024, 3), changed_grid_bbox=box)
