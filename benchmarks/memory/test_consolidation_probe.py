"""Real SQLite via H-MEM methods; synthetic, isolated evidence."""
import json
import sqlite3
import pytest
from test_cue_probe import lab
from hmem_engine import HMemEngine
from hyperdimensional import FHRRHyperdimensionalEngine
from consolidation_probe import consolidate, restore, exact_recall


def put(mem, concept='tree', session='lab', step=1):
    return mem.record_episodic_node(concept, {'step': step}, 'fixture', session, step)


def rows(mem):
    return mem._conn.execute('SELECT * FROM hmem_nodes ORDER BY node_id').fetchall()


def test_preserve_and_idempotent(lab):
    mem, _ = lab
    ids = [put(mem, step=i) for i in range(8)]
    before = rows(mem)
    r = consolidate(mem, 'lab', 'tree', ids)
    assert r == consolidate(mem, 'lab', 'tree', list(reversed(ids)))
    assert before == rows(mem)
    assert mem._conn.execute('SELECT COUNT(*) FROM hmem_concept_sources').fetchone()[0] == 1
    assert mem._conn.execute('SELECT COUNT(*) FROM hmem_concept_units').fetchone()[0] == 1
    out = restore(mem, 'lab', r)
    assert out['status'] == 'RECALLED_SOURCES'
    assert {x['node_id'] for x in out['episodes']} == set(ids)
    assert not out['facts_verified'] and not out['execution_authorized']


def test_reopen(lab):
    mem, _ = lab
    ids = [put(mem, step=i) for i in range(2)]
    r = consolidate(mem, 'lab', 'tree', ids)
    path = mem.db_path
    mem._conn.close()
    new = HMemEngine(FHRRHyperdimensionalEngine(dimension=256), path)
    try:
        assert restore(new, 'lab', r)['status'] == 'RECALLED_SOURCES'
        assert exact_recall(new, 'lab', 'tree')['status'] == 'RECALLED_SOURCES'
    finally:
        new._conn.close()


def test_missing_and_changed(lab):
    mem, _ = lab
    a, b = put(mem), put(mem, step=2)
    r = consolidate(mem, 'lab', 'tree', [a, b])
    mem._conn.execute('UPDATE hmem_nodes SET payload_json=? WHERE node_id=?', (json.dumps({'step': 8}), a))
    assert restore(mem, 'lab', r)['status'] == 'EVIDENCE_UNAVAILABLE'
    mem._conn.execute('DELETE FROM hmem_nodes WHERE node_id=?', (b,))
    assert restore(mem, 'lab', r)['episodes'] == []


def test_corrupt_manifest(lab):
    mem, _ = lab
    r = consolidate(mem, 'lab', 'tree', [put(mem)])
    with sqlite3.connect(mem.db_path) as con:
        con.execute("UPDATE hmem_concept_sources SET compressed=X'00'")
    assert restore(mem, 'lab', r)['status'] == 'EVIDENCE_UNAVAILABLE'


def test_scope_and_concept_guards(lab):
    mem, _ = lab
    a, b = put(mem), put(mem, session='other')
    r = consolidate(mem, 'lab', 'tree', [a])
    assert restore(mem, 'other', r)['status'] == 'EVIDENCE_UNAVAILABLE'
    with pytest.raises(ValueError):
        consolidate(mem, 'lab', 'tree', [a, b])
    with pytest.raises(ValueError):
        consolidate(mem, 'lab', 'plant', [a])


def test_invalid_batch_no_partial_write(lab):
    mem, _ = lab
    a = put(mem)
    before = rows(mem)
    for ids in ([], [a, a], [str(i) for i in range(17)], [a, 'missing']):
        with pytest.raises(ValueError):
            consolidate(mem, 'lab', 'tree', ids)
    assert before == rows(mem)
    assert not mem._conn.execute("SELECT name FROM sqlite_master WHERE name='hmem_concept_sources'").fetchone()


def test_exact_no_substring_wildcard_or_scope_leak(lab):
    mem, _ = lab
    a = put(mem)
    put(mem, 'treehouse')
    put(mem, 'Tree')
    put(mem, session='other')
    assert [n['node_id'] for n in exact_recall(mem, 'lab', 'tree')['episodes']] == [a]
    for cue in ('tre', '%', 'unknown'):
        assert exact_recall(mem, 'lab', cue)['status'] == 'NOT_FOUND'


def test_exact_truncation_and_no_writes(lab):
    mem, _ = lab
    for i in range(4):
        put(mem, step=i)
    before = list(mem._conn.iterdump())
    r = exact_recall(mem, 'lab', 'tree', limit=2)
    assert len(r['episodes']) == 2 and r['truncated']
    assert before == list(mem._conn.iterdump())
    with pytest.raises(ValueError):
        exact_recall(mem, 'lab', 'tree', limit=0)


def test_operational_name_guard(lab):
    mem, _ = lab
    eid = put(mem)
    mem.db_path = 'hmem_memory.db'
    with pytest.raises(ValueError):
        consolidate(mem, 'lab', 'tree', [eid])
    with pytest.raises(ValueError):
        exact_recall(mem, 'lab', 'tree')
