"""Host boundary checks against an actual temporary SQLite conceptual index."""
from unittest.mock import Mock

import pytest

from perception_hmem_route import recall_scene_concept
from test_perception_hmem_integration import APP, TEXT, logical_dump, observation, store


def invoke(memory, **overrides):
    obs = observation()
    scene = obs['scene']
    args = dict(element_id=scene['elements'][0]['element_id'],
                observation_id=scene['observation_id'], scope='fixture-a',
                read_context=lambda: dict(APP), scope_allowed=lambda s: s == 'fixture-a',
                check_active=lambda: None, recall=memory.recall_concept,
                context_authorized=True, clock=lambda: 11.)
    args.update(overrides)
    return recall_scene_concept(obs, **args)


def assert_no_disclosure(r, status):
    assert r['status'] == status
    assert r['provenance'] is None and r['memory'] is None
    assert not r['identity_verified'] and not r['facts_verified'] and not r['action_authorized']
    assert TEXT not in repr(r)


def test_success_read_only(store):
    memory, path = store
    before = logical_dump(path)
    r = invoke(memory)
    assert r['status'] == 'CANDIDATES'
    assert r['memory']['candidates'][0]['evidence'] == TEXT
    assert r['requires_revalidation'] and not r['action_authorized']
    assert logical_dump(path) == before


@pytest.mark.parametrize('overrides,status', [
    ({'context_authorized': False}, 'AUTHORIZATION_REQUIRED'),
    ({'scope_allowed': lambda s: False}, 'SCOPE_REJECTED'),
    ({'scope': 'semantic-public'}, 'SCOPE_REJECTED'),
    ({'check_active': lambda: False}, 'TASK_INACTIVE'),
    ({'read_context': lambda: None}, 'CONTEXT_CHANGED'),
])
def test_before_read_rejects_without_memory_call(store, overrides, status):
    memory, path = store
    recall = Mock(side_effect=AssertionError('must not read'))
    assert_no_disclosure(invoke(memory, recall=recall, **overrides), status)
    recall.assert_not_called()


@pytest.mark.parametrize('change,status', [
    ('scope', 'SCOPE_REJECTED'), ('budget', 'TASK_INACTIVE'),
    ('pid', 'CONTEXT_CHANGED'), ('birth', 'CONTEXT_CHANGED'),
    ('geometry', 'CONTEXT_CHANGED'), ('ttl', 'CONTEXT_CHANGED'),
])
def test_successful_recall_discarded_if_context_changes(store, change, status):
    memory, path = store
    state = dict(allowed=True, active=True, now=11., app=dict(APP))
    before = logical_dump(path)
    calls = []
    def recall(*a, **kw):
        r = memory.recall_concept(*a, **kw)
        assert r['status'] == 'CANDIDATES'
        calls.append(r['status'])
        if change == 'scope': state['allowed'] = False
        if change == 'budget': state['active'] = False
        if change == 'pid': state['app']['pid'] = 9
        if change == 'birth': state['app']['process_started'] = 2.
        if change == 'geometry': state['app']['window_rect'] = (0, 0, 99, 100)
        if change == 'ttl': state['now'] = 16.
        return r
    r = invoke(memory, recall=recall, read_context=lambda: state['app'],
               check_active=lambda: state['active'], scope_allowed=lambda s: state['allowed'],
               clock=lambda: state['now'])
    assert calls == ['CANDIDATES']
    assert_no_disclosure(r, status)
    assert logical_dump(path) == before


def test_callback_exception_does_not_leak(store):
    memory, _ = store
    def fail():
        raise RuntimeError('private-error-fixture')
    r = invoke(memory, check_active=fail)
    assert_no_disclosure(r, 'TASK_INACTIVE')
    assert 'private-error-fixture' not in repr(r)
