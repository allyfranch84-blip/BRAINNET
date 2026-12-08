"""Bounded temporal ROI sampling; no workers, models, persistence or motor input."""
import math
import time


def _rect(value):
    if (not isinstance(value, (tuple, list)) or len(value) != 4
            or any(type(v) is not int for v in value)):
        return None
    a, b, c, d = value
    return (a, b, c, d) if a < c and b < d else None


def window_context_matches(hwnd, pid, birth, bounds, context, process_started):
    """Revalidate the same window/process/geometry using the existing readers."""
    try:
        ctx = context() or {}
        return (_rect(bounds) is not None and ctx.get('hwnd') == hwnd
                and ctx.get('pid') == pid and _rect(ctx.get('window_rect')) == _rect(bounds)
                and process_started(pid) == birth)
    except Exception:
        return False


class TemporalRegion:
    """One RAM-only 32x32 grayscale baseline; caller serializes sampling."""
    def __init__(self, *, clock=time.monotonic):
        self.clock = clock
        self._baseline = None
        self._last_attempt = None

    def clear(self):
        self._baseline = None

    def sample(self, *, app, roi, context, capture, process_started, authorized=False):
        def receipt(status, **extra):
            return {'schema': 'brainnet.visual.temporal.v1', 'status': status,
                    'action_authorized': False, 'requires_revalidation': True,
                    'llm_calls': 0, 'capture_performed': False, **extra}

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
            return window_context_matches(hwnd, pid, birth, bounds, context, process_started)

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


def associate_object_samples(previous, current, *, previous_scope, current_scope,
                             previous_at, current_at):
    """K05d.0: conservative pairwise association of completed object receipts.

    Laboratory only. Scope and timestamps are supplied by the caller, not
    authenticated here. Same class and overlap are not evidence of identity.
    No capture, prediction through missing observations, persistent tracking,
    motor authority or changes to TemporalRegion's existing sampling route.
    """
    def result(status, **details):
        return {'schema': 'brainnet.visual.association.v1', 'status': status,
                'associations': [], 'identity_verified': False,
                'semantic_verified': False, 'action_authorized': False, **details}

    if (not isinstance(previous_scope, str) or not 1 <= len(previous_scope) <= 128
            or not previous_scope.strip() or previous_scope != current_scope
            or not isinstance(current_scope, str)):
        return result('SCOPE_MISMATCH')
    if (any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
            for v in (previous_at, current_at))
            or not 0 < current_at - previous_at <= 2.0):
        return result('INVALID_INTERVAL')

    def validated(receipt):
        if (not isinstance(receipt, dict)
                or receipt.get('schema') != 'brainnet.object_candidates.v1'
                or receipt.get('model') != 'YOLOX-Nano-COCO-416-raw'
                or receipt.get('status') not in ('CANDIDATES', 'EMPTY_SAMPLE')
                or type(receipt.get('model_calls')) is not int or receipt['model_calls'] != 1
                or receipt.get('semantic_verified') is not False
                or receipt.get('action_authorized') is not False
                or receipt.get('preprocessing_profile') not in ('bgr_raw_v1', 'rgb_imagenet_v1')):
            return None
        rows = receipt.get('candidates')
        if (not isinstance(rows, list) or len(rows) > 12
                or bool(rows) != (receipt['status'] == 'CANDIDATES')):
            return None
        output = []
        for row in rows:
            if not isinstance(row, dict):
                return None
            cls, box = row.get('class_id'), row.get('box')
            if (type(cls) is not int or not 0 <= cls < 80
                    or not isinstance(box, (tuple, list)) or len(box) != 4
                    or any(type(v) not in (int, float) or not math.isfinite(v)
                           or not 0 <= v <= 1 for v in box)
                    or not (box[0] < box[2] and box[1] < box[3])):
                return None
            output.append((cls, tuple(box)))
        return output

    a, b = validated(previous), validated(current)
    if a is None or b is None:
        return result('SAMPLE_UNAVAILABLE')
    if previous['preprocessing_profile'] != current['preprocessing_profile']:
        return result('PROFILE_CHANGED')

    def iou(x, y):
        inter = max(0, min(x[2], y[2])-max(x[0], y[0])) * max(0, min(x[3], y[3])-max(x[1], y[1]))
        return inter / ((x[2]-x[0])*(x[3]-x[1])+(y[2]-y[0])*(y[3]-y[1])-inter)

    edges = {(i,j): iou(x,y) for i,(cls,x) in enumerate(a)
             for j,(other,y) in enumerate(b) if cls == other and iou(x,y) >= .5}
    matches = [{'previous_index':i,'current_index':j,'class_id':a[i][0], 'iou':v}
               for (i,j),v in edges.items()
               if sum(p == i for p,q in edges) == 1 and sum(q == j for p,q in edges) == 1]
    used_a = {r['previous_index'] for r in matches}
    used_b = {r['current_index'] for r in matches}
    return result('COMPARED', associations=matches,
                  previous_unassociated=[i for i in range(len(a)) if i not in used_a],
                  current_unassociated=[j for j in range(len(b)) if j not in used_b],
                  ambiguous_previous=sorted({i for i,j in edges}-used_a),
                  ambiguous_current=sorted({j for i,j in edges}-used_b),
                  elapsed_seconds=current_at-previous_at, iou_threshold=.5,
                  scope_attested_by_caller=True)
