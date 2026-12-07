"""Internal native effects retain the caller's revocable authority, never a JSON flag."""
import threading

_READ_ONLY_MODES = frozenset((
    'dialogue_probe', 'link_probe', 'search_probe', 'viewport', 'field_probe',
    'field_hit', 'field_active', 'field_verify', 'field_submit_verify', 'link_hit',
))


def needs_native_authority(action, payload):
    if action == 'pointer_job_start':
        return True
    if action != 'local_motor_start':
        return False
    mode = payload.get('mode') if isinstance(payload, dict) else None
    return type(mode) is not str or mode not in _READ_ONLY_MODES


def native_authority_live(token):
    from execution_authority import BrowserResultGrant
    if type(token) is BrowserResultGrant:return token.live()
    return isinstance(token, threading.Event) and not token.is_set()


def capture_native_authority(action=None,key=None,payload=None):
    from execution_authority import current_authorization, require_action_allowed, current_browser_result_grant
    grant=current_browser_result_grant()
    if grant is not None:return grant.claim_native(action,key,payload)
    require_action_allowed('BROWSER_NATIVE_EFFECT')
    token = current_authorization()
    if not native_authority_live(token):
        raise PermissionError('Autoridade de efeito nativo ausente ou revogada.')
    return token
