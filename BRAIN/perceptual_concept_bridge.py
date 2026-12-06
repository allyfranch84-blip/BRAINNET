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
