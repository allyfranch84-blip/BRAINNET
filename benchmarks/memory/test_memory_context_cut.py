"""Exercise the existing shared-context consumers, with isolated observations."""
import json
from types import SimpleNamespace

import pytest
import moac_taught_relations as taught
from moac_conceptual_memory import ConceptualIndex
from cognitive_context import deliberation_context
from browser_task_plan import proposal_prompt
from situated_desktop_intent import prompt_goal
from test_memory_consumer_cut import acquire

REF = taught.PREFIX + 'interface-actions-v1'
REQUEST = 'Use o compositor sintético para preparar um texto.'


@pytest.fixture
def context_lab(tmp_path, monkeypatch):
    # Redirect only the module's root resolver to a disposable directory.
    monkeypatch.setattr(taught, '__file__', str(tmp_path / 'BRAIN' / 'moac_taught_relations.py'))
    monkeypatch.setenv('BRAINNET_MINIMAL', '1')
    monkeypatch.setenv('BRAINNET_CONTROL_SESSION', 'synthetic-fixture')
    monkeypatch.setenv('BRAINNET_SUPERVISOR_TOKEN', 'x' * 32)
    path = tmp_path / 'DATA' / 'teacher-writing' / 'hmem_test.db'
    path.parent.mkdir(parents=True)
    window = dict(hwnd=101, pid=202, started=1, app='editor.exe', minimized=False,
                  rect=(0, 0, 400, 300), monitor_refs=['m0'])
    snapshot = dict(channels={'windows': {'status': 'OBSERVED', 'age_ms': 0},
                              'spatial': {'status': 'OBSERVED'}},
                    foreground=101, windows=[window])
    browser = dict(kind='NATIVE_TAB', status='LOADED', url='https://fixture.invalid/')
    return path, snapshot, browser, window


def read(snapshot, browser):
    return deliberation_context(SimpleNamespace(), REQUEST, browser, snapshot=snapshot)


def test_same_persisted_evidence_reaches_both_prompts(context_lab):
    path, snapshot, browser, window = context_lab
    assert read(snapshot, browser)['concept_candidates'] == ()
    assert not path.exists()
    stored = acquire(ConceptualIndex(path), reference=REF)
    assert acquire(ConceptualIndex(path), reference=REF)['added'] == 0
    reader = ConceptualIndex(path, read_only=True)
    before = path.read_bytes()
    unit, = reader.query(taught.SCOPE, 'compositor sintético', role='subject')
    shared = read(snapshot, browser)
    candidate, = shared['concept_candidates']
    assert unit['source_id'] == stored['source_id']
    assert candidate['evidence_id'] == unit['unit_id']
    assert not candidate['facts_verified'] and not shared['action_authorized']
    assert shared['desktop']['windows'][0]['app'] == 'editor'
    assert shared['internal_browser']['host'] == 'fixture.invalid'
    web = json.loads(proposal_prompt(REQUEST, {'shared_context': shared}).split('Estado e solicitação: ', 1)[1])
    desktop = json.loads(prompt_goal(REQUEST, {'w0': window}, {}, [], False,
                                    shared_context=shared).split('Dados: ', 1)[1])
    assert web['state']['shared_context'] == desktop['shared_context']
    assert web['state']['shared_context']['concept_candidates'][0]['evidence_id'] == unit['unit_id']
    assert not desktop['shared_context']['action_authorized']
    assert path.read_bytes() == before


def test_stale_observation_never_becomes_live_window(context_lab):
    path, snapshot, browser, _ = context_lab
    acquire(ConceptualIndex(path), reference=REF)
    snapshot['channels']['windows']['status'] = 'STALE'
    shared = read(snapshot, browser)
    assert shared['desktop']['windows'] == []
    assert shared['concept_candidates']
    assert not shared['action_authorized']


def test_visual_origin_and_unreviewed_reference_remain_excluded(context_lab):
    path, snapshot, browser, _ = context_lab
    idx = ConceptualIndex(path)
    acquire(idx, reference=REF, origin='visual_observation')
    acquire(idx, reference=REF + '-other')
    assert read(snapshot, browser)['concept_candidates'] == ()


def test_profile_gate_does_not_read_even_valid_lesson(context_lab, monkeypatch):
    path, snapshot, browser, _ = context_lab
    acquire(ConceptualIndex(path), reference=REF)
    before = path.read_bytes()
    monkeypatch.delenv('BRAINNET_CONTROL_SESSION')
    shared = read(snapshot, browser)
    assert shared['concept_candidates'] == () and not shared['action_authorized']
    assert path.read_bytes() == before
