"""P0 source-integrity regression with real SQLite and existing consumers."""
import hashlib
import sqlite3
from types import SimpleNamespace
import zlib

import pytest
import moac_taught_relations as taught
from moac_conceptual_memory import ConceptualIndex, _source_text
from cognitive_context import deliberation_context


@pytest.mark.parametrize('data,raw', [
    (b'\x00\x00\x00', b'a'),
    (zlib.compress(b'a')[:-1], b'a'),
    (zlib.compress(b'a') + b'junk', b'a'),
    (zlib.compress(b'aa'), b'a'),
    (zlib.compress(b'\xff'), b'\xff'),
])
def test_invalid_streams_normalized(data, raw):
    with pytest.raises(ValueError, match='^SOURCE_CORRUPT$'):
        _source_text(data, hashlib.sha256(raw).hexdigest(), 1, len(raw))


def test_valid_unicode_and_wrong_digest():
    text = 'Memória conceitual: ação.'
    raw = text.encode('utf-8')
    digest = hashlib.sha256(raw).hexdigest()
    assert _source_text(zlib.compress(raw), digest, len(text), len(raw)) == text
    with pytest.raises(ValueError, match='^SOURCE_CORRUPT$'):
        _source_text(zlib.compress(raw), '0' * 64, len(text), len(raw))


@pytest.mark.parametrize('data,chars,nbytes', [(None, 1, 1), ('not a blob', 1, 1),
    (b'bad', '1', 1), (b'bad', 1, 1.5), (b'bad', 16001, 1)])
def test_invalid_metadata_normalized(data, chars, nbytes):
    with pytest.raises(ValueError, match='^SOURCE_CORRUPT$'):
        _source_text(data, '0' * 64, chars, nbytes)


def test_corrupt_source_abstains_without_mutation(tmp_path, monkeypatch):
    monkeypatch.setattr(taught, '__file__', str(tmp_path / 'BRAIN' / 'moac_taught_relations.py'))
    monkeypatch.setenv('BRAINNET_MINIMAL', '1')
    monkeypatch.setenv('BRAINNET_CONTROL_SESSION', 'synthetic-fixture')
    monkeypatch.setenv('BRAINNET_SUPERVISOR_TOKEN', 'x' * 32)
    path = tmp_path / 'DATA' / 'teacher-writing' / 'hmem_test.db'
    path.parent.mkdir(parents=True)
    subject = 'compositor sintético'
    text = 'Proposta sintética: compositor sintético permite compor rascunho.'
    ref = taught.PREFIX + 'interface-actions-v1'
    writer = ConceptualIndex(path)
    receipt = writer.ingest(taught.SCOPE, kind='document', reference=ref,
        label='Fixture isolada', text=text, proposals=[dict(kind='relation',
            roles=dict(subject=subject, predicate='enables', object='compor rascunho',
                       origin='teacher_relation_v1'), gloss='', start=0, end=len(text))])
    reader = ConceptualIndex(path, read_only=True)
    unit, = reader.query(taught.SCOPE, subject, role='subject')
    assert reader.evidence(taught.SCOPE, unit['unit_id']) == text
    request = 'Use o compositor sintético.'
    assert taught.reviewed_planning_relations(request)[0]['evidence_id'] == unit['unit_id']
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE hmem_concept_sources SET compressed=X'000000' WHERE scope=? AND source_id=?",
                     (taught.SCOPE, receipt['source_id']))
    before = path.read_bytes()
    with pytest.raises(ValueError, match='^SOURCE_CORRUPT$') as exc:
        reader.evidence(taught.SCOPE, unit['unit_id'])
    assert isinstance(exc.value.__cause__, zlib.error)
    assert taught.reviewed_planning_relations(request) == ()
    shared = deliberation_context(SimpleNamespace(), request, {}, snapshot={})
    assert shared['concept_candidates'] == () and not shared['action_authorized']
    assert path.read_bytes() == before
