"""Bridge an already authorized UI scene to existing conceptual recall.

No sensor acquisition, memory initialization, model, write or motor authority.
Only canonical UI kinds are queried; observed names and OCR text stay local.
"""
import math
import time

from ui_ontology import UIKind, kind_from_role


def recall_perceived_kind(observation, *, element_id, observation_id, current_app,
                          scope, recall, context_authorized=False, limit=8,
                          clock=time.monotonic):
    """Return attributed proposals for one selected element.

    The trusted caller supplies the authorized scope, existing H-MEM recall
    method and independently revalidated window identity, geometry and scene ID.
    This function is not an authorization mechanism or a native revalidation.
    """
    result = {'schema': 'brainnet.perception.concept.v1',
              'status': 'UNAVAILABLE', 'provenance': None, 'memory': None,
              'identity_verified': False, 'facts_verified': False,
              'action_authorized': False, 'requires_revalidation': True}
    if context_authorized is not True:
        return {**result, 'status': 'AUTHORIZATION_REQUIRED'}
    if (not isinstance(scope, str) or not 1 <= len(scope) <= 80 or
            any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in scope)
            or type(limit) is not int or not 1 <= limit <= 16):
        raise ValueError('INVALID_LOOKUP_CONTEXT')
    if not callable(recall):
        return {**result, 'status': 'MEMORY_UNAVAILABLE'}
    if not isinstance(observation, dict) or observation.get('status') != 'OBSERVED':
        return {**result, 'status': 'OBSERVATION_UNAVAILABLE'}
    scene = observation.get('scene')
    if not isinstance(scene, dict) or not isinstance(current_app, dict):
        return {**result, 'status': 'CONTEXT_CHANGED'}
    app = scene.get('app') or {}
    frame = scene.get('frame') or {}
    timestamp = scene.get('observed_at')
    now = clock()
    birth = current_app.get('process_started')
    if (not isinstance(observation_id, str) or not observation_id
            or scene.get('observation_id') != observation_id
            or type(timestamp) not in (int, float) or not math.isfinite(timestamp)
            or not 0 <= now - timestamp <= 5
            or type(birth) not in (int, float) or not math.isfinite(birth) or birth <= 0
            or app.get('process_started') != birth
            or any(type(current_app.get(k)) is not int or current_app[k] <= 0
                   or app.get(k) != current_app[k] for k in ('hwnd', 'pid'))
            or not isinstance(current_app.get('window_rect'), (list, tuple))
            or len(current_app['window_rect']) != 4
            or tuple(frame.get('window_rect') or ()) != tuple(current_app['window_rect'])):
        return {**result, 'status': 'CONTEXT_CHANGED'}
    if not isinstance(element_id, str) or not element_id:
        return {**result, 'status': 'ELEMENT_UNAVAILABLE'}
    matches = [e for e in scene.get('elements', ()) if e.get('element_id') == element_id]
    if len(matches) != 1:
        return {**result, 'status': 'ELEMENT_UNAVAILABLE'}
    element = matches[0]
    evidence = [e for e in element.get('evidence', ()) if e.get('source') in ('UIA', 'DOM', 'OCR', 'VISION')]
    roles = {kind_from_role(e.get('role')) for e in evidence} - {UIKind.UNKNOWN}
    kind = kind_from_role(element.get('role'))
    if len(roles) > 1:
        return {**result, 'status': 'AMBIGUOUS_KIND'}
    if kind is UIKind.UNKNOWN or roles != {kind}:
        return {**result, 'status': 'KIND_UNAVAILABLE'}
    provenance = {'observation_id': observation_id, 'element_id': element_id,
                  'observed_at': timestamp, 'clock': 'monotonic_session',
                  'kind': kind.value, 'sources': sorted({e['source'] for e in evidence
                                                       if kind_from_role(e.get('role')) == kind}),
                  'basis': 'CATALOG_KIND_HYPOTHESIS'}
    result['provenance'] = provenance
    try:
        memory = recall(scope, kind.value, role='subject', limit=limit)
    except Exception:
        return {**result, 'status': 'MEMORY_UNAVAILABLE'}
    if not isinstance(memory, dict) or memory.get('scope') != scope or memory.get('status') not in (
            'CANDIDATES', 'TRUNCATED', 'NO_MATCH'):
        return {**result, 'status': 'MEMORY_UNAVAILABLE'}
    return {**result, 'status': memory['status'], 'memory': memory}


def recall_revalidated_kind(observation, *, element_id, observation_id, scope,
                            recall, read_context, check_active, scope_allowed=None,
                            context_authorized=False, limit=8, clock=time.monotonic):
    """Host-only composition of the existing scene bridge and read-only recall.

    The host owns scope authorization, task budget and native revalidation.
    read_context must return the current authorized binding, not an echo of the
    observation: {"scope": str, "observation_id": str, "app": dict}.
    No capture, worker, memory initialization, model, write or public endpoint.
    Revalidate before and after recall; no candidate survives invalidation.
    This is cooperative cancellation, not a timeout for a blocking callback.
    """
    def rejected(status):
        return {'schema': 'brainnet.perception.concept.v1',
                'status': status, 'provenance': None, 'memory': None,
                'identity_verified': False, 'facts_verified': False,
                'action_authorized': False, 'requires_revalidation': True,
                'context_rechecked': False}

    if context_authorized is not True:
        return rejected('AUTHORIZATION_REQUIRED')
    if not callable(read_context) or not callable(check_active):
        return rejected('CONTEXT_UNAVAILABLE')

    def active():
        try:
            return check_active() is not False
        except Exception:
            return False

    def allowed():
        try:
            return scope_allowed is None or scope_allowed(scope) is True
        except Exception:
            return False

    def binding():
        try:
            c = read_context()
            if (not isinstance(c, dict) or c.get('scope') != scope
                    or c.get('observation_id') != observation_id
                    or not isinstance(c.get('app'), dict)):
                return None
            app = c['app']
            rect = app.get('window_rect')
            if (not isinstance(rect, (list, tuple)) or len(rect) != 4
                    or any(type(v) is not int for v in rect)
                    or not (rect[0] < rect[2] and rect[1] < rect[3])):
                return None
            return {'hwnd': app.get('hwnd'), 'pid': app.get('pid'),
                    'process_started': app.get('process_started'),
                    'window_rect': tuple(rect)}
        except Exception:
            return None

    if not active():
        return rejected('TASK_INACTIVE')
    if not allowed():
        return rejected('SCOPE_REJECTED')
    before = binding()
    if before is None:
        return rejected('CONTEXT_CHANGED')
    if not active():
        return rejected('TASK_INACTIVE')
    if not allowed():
        return rejected('SCOPE_REJECTED')
    def guarded_recall(s, value, **kwargs):
        if s != scope or not active() or not allowed():
            raise ValueError('CONTEXT_UNAVAILABLE')
        return recall(s, value, **kwargs)
    # Existing bridge validates observation, element, ontology and scope.
    # It remains the sole source of the query and memory receipt.
    result = recall_perceived_kind(observation, element_id=element_id,
        observation_id=observation_id, current_app=before, scope=scope,
        recall=guarded_recall, context_authorized=True, limit=limit, clock=clock)
    if not active():
        return rejected('TASK_INACTIVE')
    if not allowed():
        return rejected('SCOPE_REJECTED')
    if result['status'] not in ('CANDIDATES', 'TRUNCATED', 'NO_MATCH'):
        return result
    after = binding()
    if not active():
        return rejected('TASK_INACTIVE')
    if after is None or before != after:
        return rejected('CONTEXT_CHANGED')
    try:
        stamp = result['provenance']['observed_at']
        age = clock() - stamp
        if not math.isfinite(age) or not 0 <= age <= 5:
            return rejected('CONTEXT_CHANGED')
    except (TypeError, KeyError, ValueError, OverflowError):
        return rejected('CONTEXT_CHANGED')
    if not allowed():
        return rejected('SCOPE_REJECTED')
    # Never remove the underlying need for revalidation before future use.
    return {**result, 'context_rechecked': True}


def recall_revalidated_object(*, track, scope, recall, read_scene, check_active,
                              scope_allowed, context_authorized=False, limit=8,
                              min_score=0.5, clock=time.monotonic):
    """Read attributed concepts for one current YOLOX hypothesis, never identity.

    read_scene must independently call the authorized current_scene reader.
    No capture, initialization, writes or model inference are performed here.
    """
    def rejected(status):
        return {'schema': 'brainnet.perception.object_concept.v1',
                'status': status, 'provenance': None, 'memory': None,
                'identity_verified': False, 'facts_verified': False,
                'action_authorized': False, 'requires_revalidation': True,
                'context_rechecked': False}

    if context_authorized is not True:
        return rejected('AUTHORIZATION_REQUIRED')
    if (not isinstance(scope, str) or not 1 <= len(scope) <= 80
            or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in scope)
            or type(limit) is not int or not 1 <= limit <= 16
            or type(track) is not int or track <= 0
            or type(min_score) not in (int, float) or not 0.5 <= min_score <= 1):
        return rejected('INVALID_LOOKUP_CONTEXT')

    def permitted():
        return check_active() is True and scope_allowed(scope) is True

    def binding():
        observation = read_scene()
        if observation.get('status') != 'OBSERVED_SAMPLE':
            return None
        scene = observation.get('scene') or {}
        stamp = scene.get('observed_at')
        monitor = observation.get('monitor')
        if (type(monitor) is not int or monitor <= 0
                or type(stamp) not in (int, float)
                or not 0 <= clock() - stamp <= 6
                or scene.get('detector_status') != 'CANDIDATES'):
            return None
        matches = [row for row in scene.get('candidates', ())
                   if row.get('track') == track]
        if len(matches) != 1:
            return None
        row = matches[0]
        label, score = row.get('kind'), row.get('score')
        if (row.get('source') != 'YOLOX' or not isinstance(label, str)
                or not 1 <= len(label) <= 40
                or not all(c in 'abcdefghijklmnopqrstuvwxyz0123456789 -' for c in label)
                or type(score) not in (int, float) or not min_score <= score <= 1):
            return None
        box = row.get('box')
        if (not isinstance(box, (list, tuple)) or len(box) != 4
                or not all(type(v) in (int, float) and 0 <= v <= 1 for v in box)
                or not (box[0] < box[2] and box[1] < box[3])):
            return None
        return (monitor, stamp, track, label, score, tuple(box))

    try:
        if not permitted():
            return rejected('CONTEXT_REJECTED')
        before = binding()
        if before is None or not permitted():
            return rejected('CONTEXT_CHANGED')
        memory = recall(scope, before[3], role='subject', limit=limit)
        if not permitted() or binding() != before or not permitted():
            return rejected('CONTEXT_CHANGED')
        if (not isinstance(memory, dict) or memory.get('scope') != scope
                or memory.get('status') not in ('CANDIDATES', 'TRUNCATED', 'NO_MATCH')):
            return rejected('MEMORY_UNAVAILABLE')
    except Exception:
        return rejected('CONTEXT_OR_MEMORY_UNAVAILABLE')
    return {**rejected(memory['status']), 'context_rechecked': True,
            'provenance': {'monitor': before[0], 'observed_at': before[1],
                           'track': track, 'kind': before[3], 'score': before[4],
                           'box': list(before[5]), 'source': 'YOLOX',
                           'basis': 'DETECTOR_KIND_HYPOTHESIS'},
            'memory': memory}
