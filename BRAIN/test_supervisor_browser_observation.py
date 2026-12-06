from types import SimpleNamespace
from supervisor_browser_observation import observe_browser_structure

class Host:
    def __init__(self, after=None):
        self.ctx = {'ok': True, 'scope': 'INTERNAL_BROWSER', 'status': 'LOADED', 'tab_id': 'private-tab', 'url': 'https://example.org/private', 'generation': 1}
        self.after = after
        self.calls = 0
    def call(self, mode):
        assert mode == 'active_context'
        self.calls += 1
        return dict(self.ctx, **(self.after or {})) if self.calls > 1 else dict(self.ctx)

def probe(host, ctx, mode, *, budget):
    assert mode == 'field_probe'
    return {'raw': 'private secret'}

def classify(data):
    return {'status': 'OBSERVED', 'kind': 'conversation_interface', 'fields': [{'id': 'private-id', 'label': 'private secret', 'concept': 'message_composer', 'evidence': ['text_entry', 'private secret']}]}

def run(host, op=probe, fn=classify):
    return observe_browser_structure(SimpleNamespace(_embedded_browser=host), op, fn)

def test_sanitized_scene():
    r = run(Host())
    assert r['status'] == 'OBSERVED_STRUCTURE'
    assert r['fields'] == [{'concept': 'message_composer', 'evidence': ['text_entry']}]
    assert 'private' not in str(r)
    assert not r['pixels_observed'] and not r['function_verified'] and not r['action_executed']

def test_changed_tab():
    assert run(Host({'generation': 2}))['status'] == 'TARGET_CHANGED'

def test_external_scope():
    h = Host(); h.ctx['scope'] = 'EXTERNAL'
    def forbidden(*args, **kwargs): raise AssertionError('must not probe')
    assert run(h, forbidden)['status'] == 'NO_LOADED_INTERNAL_TAB'
    assert h.calls == 1

def test_incomplete():
    assert run(Host(), fn=lambda p: {'status': 'UNAVAILABLE'})['status'] == 'PERCEPTION_INCOMPLETE'

def test_missing_host():
    assert run(None)['status'] == 'NO_BROWSER_HOST'


def test_native_context_error_is_not_empty():
    h = Host(); h.ctx['ok'] = False
    assert run(h)['status'] == 'CONTEXT_UNAVAILABLE'


def test_probe_exception_is_redacted():
    def fail(*args, **kwargs): raise RuntimeError('private secret')
    result = run(Host(), op=fail)
    assert result['status'] == 'FIELD_PROBE_FAILED'
    assert 'private' not in str(result)
