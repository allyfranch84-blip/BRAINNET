"""Consume an authorized scene via the existing perception -> H-MEM bridge.

Host boundary only. The caller supplies the task, scope and native-context
checks, and the existing read-only recall method. No capture, worker, memory
creation, policy change or motor action. No result retained across calls.
"""
import math
import time

from perceptual_concept_bridge import recall_perceived_kind


def recall_scene_concept(observation, *, element_id, observation_id, scope,
                         read_context, scope_allowed, check_active, recall,
                         context_authorized=False, limit=8, clock=time.monotonic):
    """Discard even successful recall when the host context changes during it.

    The callbacks belong to the trusted host; this is not an authority grant.
    The host must validate the observation, scope and budget again at delivery.
    The checks are not atomic with native observation or SQLite reads.
    """
    def reject(status):
        return {'schema': 'brainnet.perception.concept.v1', 'status': status,
                'provenance': None, 'memory': None, 'identity_verified': False,
                'facts_verified': False, 'action_authorized': False,
                'requires_revalidation': True}

    if context_authorized is not True:
        return reject('AUTHORIZATION_REQUIRED')
    if not all(callable(fn) for fn in (read_context, scope_allowed, check_active, recall, clock)):
        return reject('UNAVAILABLE')
    if (not isinstance(scope, str) or not 1 <= len(scope) <= 80
            or not all(c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in scope)
            or scope == 'semantic-public' or type(limit) is not int or not 1 <= limit <= 16):
        return reject('SCOPE_REJECTED')
    if not isinstance(observation, dict) or observation.get('status') != 'OBSERVED':
        return reject('OBSERVATION_UNAVAILABLE')
    scene = observation.get('scene')
    if not isinstance(scene, dict):
        return reject('OBSERVATION_UNAVAILABLE')

    def active():
        try:
            return check_active() is not False
        except Exception:
            return False

    def allowed():
        try:
            return scope_allowed(scope) is True
        except Exception:
            return False

    def context():
        try:
            app = read_context()
            if not isinstance(app, dict):
                return None
            rect = app.get('window_rect')
            birth = app.get('process_started')
            if (any(type(app.get(k)) is not int or app[k] <= 0 for k in ('hwnd', 'pid'))
                    or type(birth) not in (int, float) or not math.isfinite(birth) or birth <= 0
                    or not isinstance(rect, (tuple, list)) or len(rect) != 4
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in rect)
                    or not (rect[0] < rect[2] and rect[1] < rect[3])):
                return None
            # Copy immutable identity and geometry; avoid comparing a mutable dict to itself.
            return {'hwnd': app['hwnd'], 'pid': app['pid'], 'process_started': birth,
                    'window_rect': tuple(rect)}
        except Exception:
            return None

    if not active():
        return reject('TASK_INACTIVE')
    if not allowed():
        return reject('SCOPE_REJECTED')
    before = context()
    if before is None:
        return reject('CONTEXT_CHANGED')
    if not active():
        return reject('TASK_INACTIVE')
    if not allowed():
        return reject('SCOPE_REJECTED')
    # Check the same budget and scope at the actual recall boundary.
    def guarded_recall(s, value, **kwargs):
        if s != scope or not active() or not allowed():
            raise ValueError('CONTEXT_UNAVAILABLE')
        return recall(s, value, **kwargs)

    timestamp = scene.get('observed_at')
    try:
        result = recall_perceived_kind(observation, element_id=element_id,
            observation_id=observation_id, current_app=before, scope=scope,
            recall=guarded_recall, context_authorized=True, limit=limit, clock=clock)
    except Exception:
        return reject('OBSERVATION_UNAVAILABLE')
    if not active():
        return reject('TASK_INACTIVE')
    if not allowed():
        return reject('SCOPE_REJECTED')
    after = context()
    try:
        now = clock()
        fresh = (type(now) in (int, float) and math.isfinite(now)
                 and type(timestamp) in (int, float) and math.isfinite(timestamp)
                 and 0 <= now-timestamp <= 5)
    except Exception:
        fresh = False
    if (after != before or not fresh or scene.get('observation_id') != observation_id
            or scene.get('observed_at') != timestamp):
        return reject('CONTEXT_CHANGED')
    if not active():
        return reject('TASK_INACTIVE')
    if not allowed():
        return reject('SCOPE_REJECTED')
    return result
