"""P63 smoke tests: actual indexed producer and existing planning consumer.
Synthetic annotated input, no language/visual extractor, actuators or runtime.
"""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
import moac_taught_relations as taught
from moac_conceptual_memory import ConceptualIndex

REF = taught.PREFIX + 'integration-fixture-v1'
SCOPE = taught.SCOPE


def acquire(index, *, scope=SCOPE, reference=REF, origin='teacher_relation_v1',
            subject='compositor sintético', obj='compor um rascunho'):
    text = 'Fixture atribuída: ' + subject + ' permite ' + obj + '.'
    roles = dict(subject=subject, predicate='enables', object=obj, origin=origin)
    return index.ingest(scope, kind='document', reference=reference, label='Fixture isolada',
                        text=text, proposals=[dict(kind='relation', roles=roles, gloss='',
                                                  start=0, end=len(text))])


def test_shared_unit_reaches_existing_consumer(tmp_path):
    path = tmp_path / 'hmem_test.db'
    writer = ConceptualIndex(path)
    acquire(writer, reference=REF + '-unreviewed')
    request = 'Use o compositor sintético para preparar um texto.'
    assert taught.planning_relations(ConceptualIndex(path, read_only=True), request, reference=REF) == ()
    stored = acquire(writer)
    assert stored['added'] == 1 and acquire(writer)['added'] == 0
    reader = ConceptualIndex(path, read_only=True)
    before = path.read_bytes()
    unit, = [r for r in reader.query(SCOPE, 'compositor sintético', role='subject')
             if r['source_id'] == stored['source_id']]
    candidate, = taught.planning_relations(reader, request, reference=REF)
    assert candidate['evidence_id'] == unit['unit_id']
    assert candidate['object'] == unit['roles']['object']
    assert reader.evidence(SCOPE, unit['unit_id']).startswith('Fixture atribuída:')
    assert not candidate['facts_verified'] and not unit['facts_verified']
    assert path.read_bytes() == before


def test_reopen_new_process(tmp_path):
    path = tmp_path / 'hmem_test.db'
    index = ConceptualIndex(path)
    acquire(index)
    before = path.read_bytes()
    expected, = taught.planning_relations(ConceptualIndex(path, read_only=True),
                                         'compositor sintético', reference=REF)
    script = '''import json, sys
sys.path.insert(0, sys.argv[1])
from moac_conceptual_memory import ConceptualIndex
from moac_taught_relations import planning_relations
print(json.dumps(planning_relations(ConceptualIndex(sys.argv[2], read_only=True),
                                   'compositor sintético', reference=sys.argv[3])))'''
    out = subprocess.run([sys.executable, '-c', script, str(Path(taught.__file__).parent),
                          str(path), REF], capture_output=True, text=True, check=True, timeout=30)
    assert json.loads(out.stdout) == [expected]
    assert path.read_bytes() == before


def test_non_teacher_and_other_scope_do_not_leak(tmp_path):
    path = tmp_path / 'hmem_test.db'
    index = ConceptualIndex(path)
    acquire(index, scope='visual_lab')
    acquire(index, origin='visual_observation', obj='hipótese visual')
    acquire(index, reference=REF + '-unreviewed', obj='fonte não revisada')
    reader = ConceptualIndex(path, read_only=True)
    assert taught.planning_relations(reader, 'compositor sintético', reference=REF) == ()
    # Documents the current gap: visual origin is not automatically a lesson.
    acquire(index)
    candidate, = taught.planning_relations(reader, 'compositor sintético', reference=REF)
    assert candidate['object'] == 'compor um rascunho'
    assert taught.planning_relations(reader, 'identidade ausente', reference=REF) == ()


def test_read_only_missing_store_not_created(tmp_path):
    path = tmp_path / 'missing.db'
    with pytest.raises(sqlite3.OperationalError):
        taught.planning_relations(ConceptualIndex(path, read_only=True),
                                  'compositor sintético', reference=REF)
    assert not path.exists()
