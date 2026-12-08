"""Proposed integration gate: real scene graph, real H-MEM read API, temporary DB.
Native UI acquisition and authority remain outside this test.
"""
import sqlite3
from contextlib import closing

import pytest

from hmem_engine import HMemEngine
from moac_conceptual_memory import ConceptualIndex
from perceptual_concept_bridge import recall_perceived_kind
from ui_scene_graph import build_scene_graph

APP = {'hwnd': 7, 'pid': 8, 'process_started': 1., 'window_rect': (0, 0, 100, 100)}
TEXT = 'A test button represents an available control.'


@pytest.fixture
def store(tmp_path):
    # This read-only API uses db_path only; bypass constructor to avoid all
    # default operational DB initialization and unrelated VSA dependencies.
    path = tmp_path / 'integration.sqlite'
    writer = ConceptualIndex(path)
    for scope, text in [('fixture-a', TEXT), ('fixture-b', 'Other scope only.')]:
        writer.ingest(scope, kind='document', reference='fixture:' + scope,
                      label='Synthetic test document', text=text,
                      proposals=[{'kind': 'relation', 'roles': {'subject': 'Button',
                          'predicate': 'represents', 'object': 'control'},
                          'gloss': '', 'start': 0, 'end': len(text)}])
    memory = HMemEngine.__new__(HMemEngine)
    memory.db_path = str(path)
    return memory, path


def observation(role='ButtonControl'):
    graph = build_scene_graph(app=APP, frame={'window_rect': APP['window_rect']},
        uia=[{'control_type': role, 'runtime_id': (1, 2), 'name': 'private-fixture-label',
              'rect': (10, 10, 30, 30), 'is_enabled': True, 'is_offscreen': False}],
        observed_at=10.)
    return {'status': 'OBSERVED', 'scene': graph.to_dict()}


def invoke(memory, observed, **overrides):
    scene = observed['scene']
    kwargs = dict(element_id=scene['elements'][0]['element_id'],
                  observation_id=scene['observation_id'], current_app=APP,
                  scope='fixture-a', recall=memory.recall_concept,
                  context_authorized=True, clock=lambda: 11.)
    kwargs.update(overrides)
    return recall_perceived_kind(observed, **kwargs)


def logical_dump(path):
    with closing(sqlite3.connect(path)) as con:
        return tuple(con.iterdump())


def test_scene_to_persisted_concept(store):
    memory, path = store
    before = logical_dump(path)
    observed = observation()
    r = invoke(memory, observed)
    assert r['status'] == 'CANDIDATES'
    assert r['provenance']['kind'] == 'Button'
    assert r['provenance']['observation_id'] == observed['scene']['observation_id']
    assert r['provenance']['sources'] == ['UIA']
    assert r['memory']['value'] == 'button'
    assert len(r['memory']['candidates']) == 1
    item = r['memory']['candidates'][0]
    assert item['scope'] == 'fixture-a' and item['evidence'] == TEXT
    assert item['reference'] == 'fixture:fixture-a'
    assert not item['facts_verified'] and not item['execution_authorized']
    assert not r['identity_verified'] and not r['action_authorized']
    assert 'private-fixture-label' not in repr(r)
    assert 'Other scope only.' not in repr(r)
    assert logical_dump(path) == before


@pytest.mark.parametrize('kwargs,status', [
    ({'context_authorized': False}, 'AUTHORIZATION_REQUIRED'),
    ({'clock': lambda: 16.}, 'CONTEXT_CHANGED'),
    ({'current_app': {**APP, 'process_started': 2.}}, 'CONTEXT_CHANGED'),
    ({'current_app': {**APP, 'window_rect': (0, 0, 99, 100)}}, 'CONTEXT_CHANGED'),
    ({'observation_id': 'wrong'}, 'CONTEXT_CHANGED'),
    ({'scope': 'fixture-empty'}, 'NO_MATCH'),
])
def test_context_scope_and_abstention(store, kwargs, status):
    memory, path = store
    before = logical_dump(path)
    r = invoke(memory, observation(), **kwargs)
    assert r['status'] == status and not r['action_authorized']
    if status == 'NO_MATCH':
        assert r['memory']['candidates'] == []
    else:
        assert r['memory'] is None
    assert logical_dump(path) == before


def test_unknown_kind_does_not_become_button(store):
    memory, path = store
    before = logical_dump(path)
    r = invoke(memory, observation('UnrecognizedControl'))
    assert r['status'] == 'KIND_UNAVAILABLE' and r['memory'] is None
    assert logical_dump(path) == before


def test_corrupt_source_fails_closed(store):
    memory, path = store
    with closing(sqlite3.connect(path)) as con, con:
        con.execute('UPDATE hmem_concept_sources SET compressed=? WHERE scope=?',
                    (b'corrupt-fixture', 'fixture-a'))
    before = logical_dump(path)
    r = invoke(memory, observation())
    assert r['status'] == 'MEMORY_UNAVAILABLE' and r['memory'] is None
    assert not r['action_authorized'] and logical_dump(path) == before
