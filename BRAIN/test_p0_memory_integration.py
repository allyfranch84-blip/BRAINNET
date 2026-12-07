"""Synthetic source-index fixtures, actual read-only retrieval, no model or actuator."""
import hashlib
import sqlite3
import zlib
from types import SimpleNamespace

import pytest
import cognitive_context as context
from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE

SCHEMA = '''CREATE TABLE hmem_concept_sources (
 scope TEXT NOT NULL, source_id TEXT NOT NULL, kind TEXT NOT NULL,
 reference TEXT NOT NULL, label TEXT NOT NULL, digest TEXT NOT NULL,
 compressed BLOB NOT NULL, chars INTEGER NOT NULL, raw_bytes INTEGER NOT NULL,
 created REAL NOT NULL, PRIMARY KEY(scope,source_id));
CREATE TABLE hmem_public_source_keys (
 scope TEXT NOT NULL, lookup_key TEXT NOT NULL, source_id TEXT NOT NULL,
 PRIMARY KEY(scope,lookup_key,source_id));'''


def add(con, key, title, body, rev, *, scope=PUBLIC_SCOPE, kind='public'):
    digest = hashlib.sha256(body.encode()).hexdigest()
    sid = hashlib.sha256((title+str(rev)+digest).encode()).hexdigest()
    con.execute('INSERT INTO hmem_concept_sources VALUES(?,?,?,?,?,?,?,?,?,?)',
        (scope, sid, kind, f'https://pt.wikipedia.org/?oldid={rev}', title, digest,
         zlib.compress(body.encode()), len(body), len(body.encode()), rev))
    con.execute('INSERT INTO hmem_public_source_keys VALUES(?,?,?)', (scope, key, sid))
    return sid


@pytest.fixture
def store(tmp_path):
    p = tmp_path/'hmem_memory.db'
    with sqlite3.connect(p) as con:
        con.executescript(SCHEMA)
        add(con, 'lira', 'Lira (instrumento)', 'Lira é um instrumento musical.', 1)
        add(con, 'lira', 'Lira (astronomia)', 'Lira é uma constelação.', 2)
        add(con, 'lira', 'Private fixture', 'Never expose this.', 3, scope='private')
        add(con, 'lira', 'Wrong kind', 'Never expose this either.', 4, kind='document')
        add(con, 'ponte orbital', 'Ponte orbital', 'Uma proposta de estrutura.', 5)
    return p


def test_distinct_senses_without_relations_or_writes(store):
    before = store.read_bytes()
    result = ConceptualIndex(store, read_only=True).public_entity_mentions('Explique LIRA.')
    assert result['status'] == 'CANDIDATES'
    assert {c['title'] for c in result['candidates']} == {'Lira (instrumento)', 'Lira (astronomia)'}
    assert len({c['source_id'] for c in result['candidates']}) == 2
    assert all(not c['identity_verified'] and not c['facts_verified'] and not c['execution_authorized']
               for c in result['candidates'])
    assert 'Never expose' not in repr(result) and not result['action_authorized']
    assert store.read_bytes() == before


def test_whole_mentions_and_multiword(store):
    index = ConceptualIndex(store, read_only=True)
    assert index.public_entity_mentions('lirasuper')['status'] == 'NO_MATCH'
    assert index.public_entity_mentions('ponte')['status'] == 'NO_MATCH'
    assert index.public_entity_mentions('Mostre a ponte orbital!')['candidates'][0]['title'] == 'Ponte orbital'


def test_lazy_hmem_path_and_cancellation(store, monkeypatch):
    monkeypatch.setattr(context, '__file__', str(store.parent/'cognitive_context.py'))
    bridge = SimpleNamespace(_kernel=SimpleNamespace(_kiwix_hmem=None))
    checks = []
    result = context.shared_public_entity_memory(bridge, 'Lira', lambda: checks.append(1))
    assert len(result['candidates']) == 2 and len(checks) == 2
    assert bridge._kernel._kiwix_hmem is None
    def cancel():
        raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError, match='cancelled'):
        context.shared_public_entity_memory(bridge, 'Lira', cancel)


def test_missing_database_not_created(tmp_path, monkeypatch):
    monkeypatch.setattr(context, '__file__', str(tmp_path/'cognitive_context.py'))
    b = SimpleNamespace(_kernel=SimpleNamespace(_kiwix_hmem=None))
    assert context.shared_public_entity_memory(b, 'Lira')['status'] == 'NOT_INITIALIZED'
    assert not (tmp_path/'hmem_memory.db').exists()


def test_corruption_abstains_all(store):
    with sqlite3.connect(store) as con:
        con.execute("UPDATE hmem_concept_sources SET compressed=X'00' WHERE label='Lira (instrumento)'")
    before = store.read_bytes()
    result = ConceptualIndex(store, read_only=True).public_entity_mentions('Lira')
    assert result['status'] == 'EVIDENCE_UNAVAILABLE' and result['candidates'] == []
    assert store.read_bytes() == before


def test_no_silent_truncation(store):
    with sqlite3.connect(store) as con:
        for rev in range(10, 13):
            add(con, 'lira', 'Outro sentido', 'Outra versão.', rev)
    result = ConceptualIndex(store, read_only=True).public_entity_mentions('Lira')
    assert result['status'] == 'SEARCH_INCOMPLETE' and result['candidates'] == []


def test_readonly_required_and_legacy_empty(tmp_path):
    p = tmp_path/'old.db'
    sqlite3.connect(p).close()
    index = ConceptualIndex(p, read_only=True)
    before = p.read_bytes()
    assert index.public_entity_mentions('Lira')['status'] == 'INDEX_UNAVAILABLE'
    assert p.read_bytes() == before
    with pytest.raises(ValueError, match='READ_ONLY_REQUIRED'):
        ConceptualIndex(p).public_entity_mentions('Lira')


def test_translator_receives_competing_sources_before_inference(store, monkeypatch):
    import json
    import intent_translation
    import moac_taught_relations
    monkeypatch.setattr(context, '__file__', str(store.parent/'cognitive_context.py'))
    monkeypatch.setattr(moac_taught_relations, 'reviewed_planning_relations', lambda *a: ())
    prompts = []
    def backend(prompt, **kwargs):
        prompts.append(json.loads(prompt[prompt.index('{"message":'):]))
        return SimpleNamespace(text='{"effect":"answer","kind":"abstract","target":"Lira"}',
                               finish_reason='stop', model='fixture', output_tokens=12)
    b = SimpleNamespace(_kernel=SimpleNamespace(_kiwix_hmem=None), _budgeted_conversation=backend)
    budget = SimpleNamespace(check_active=lambda: None)
    before = store.read_bytes()
    decision, receipt = intent_translation.translate(b, 'O que é Lira?', budget)
    evidence = prompts[0]['context']['entity_memory']
    assert evidence['status'] == 'CANDIDATES' and len(evidence['candidates']) == 2
    assert decision['effect'] == 'answer' and not receipt['action_authorized']
    assert len(prompts) == 1 and store.read_bytes() == before
