"""SQLite integration for the exercised H-MEM/P61/FHRR methods, synthetic input."""
import math
import sqlite3
import pytest
from abstract_understanding import Observation, Relation, Proposal
from hmem_engine import HMemEngine
from hyperdimensional import FHRRHyperdimensionalEngine
from reconstructive_probe import remember
from cue_probe import recover


@pytest.fixture
def lab(tmp_path):
    engine = FHRRHyperdimensionalEngine(dimension=10000)
    memory = HMemEngine(engine, str(tmp_path / 'hmem_test.db'))
    yield memory, engine
    memory._conn.close()


def add(memory, triples, session='lab'):
    eid = memory.record_episodic_node('fixture', {}, 'text-only', session)
    pairs = [(Proposal(Relation(a, p, b, session, n), Observation('text', eid)),
              f'{a} {p} {b}; negative={n}') for a, p, b, n in triples]
    receipt = remember(memory, session, eid, pairs)
    assert remember(memory, session, eid, pairs) == receipt
    return eid


def test_reopen_without_receipt(lab):
    mem, engine = lab
    eid = add(mem, [('gate', 'enables', 'passage', False), ('gate', 'has_part', 'hinge', False)])
    path = mem.db_path
    mem._conn.close()
    other = HMemEngine(FHRRHyperdimensionalEngine(dimension=10000), path)
    try:
        r = recover(other, 'lab', [{'object': 'hinge'}], vsa=engine)
        assert r['status'] == 'RECALLED_PROPOSAL' and r['memory']['episode_id'] == eid
        assert len(r['memory']['conceptual']) == 2 and len(r['memory']['semantic']) == 2
        assert not r['facts_verified'] and not r['execution_authorized']
        assert math.isfinite(r['candidates'][0]['association_score'])
    finally:
        other._conn.close()


def test_ambiguous_and_multi_cue(lab):
    mem, engine = lab
    eid = add(mem, [('gate', 'enables', 'passage', False), ('gate', 'has_part', 'hinge', False)])
    add(mem, [('gate', 'enables', 'passage', False), ('gate', 'has_part', 'motor', False)])
    a = recover(mem, 'lab', [{'subject': 'gate'}], vsa=engine)
    assert a['status'] == 'AMBIGUOUS' and a['memory'] is None and len(a['candidates']) == 2
    b = recover(mem, 'lab', [{'subject': 'gate'}, {'object': 'hinge'}])
    assert b['memory']['episode_id'] == eid


def test_no_false_recall(lab):
    mem, engine = lab
    add(mem, [('gate', 'enables', 'passage', False)])
    assert recover(mem, 'lab', [{'subject': 'unknown'}], vsa=engine)['status'] == 'NOT_FOUND'
    assert recover(mem, 'lab', [{'subject': 'passage', 'object': 'gate'}])['status'] == 'NOT_FOUND'
    assert recover(mem, 'lab', [{'subject': 'gate', 'predicate': 'causes'}])['status'] == 'NOT_FOUND'


def test_polarity_and_scope(lab):
    mem, _ = lab
    add(mem, [('gate', 'enables', 'passage', False)], 'private')
    eid = add(mem, [('gate', 'enables', 'passage', True)])
    assert recover(mem, 'lab', [{'subject': 'gate', 'negative': False}])['status'] == 'NOT_FOUND'
    assert recover(mem, 'lab', [{'subject': 'gate', 'negative': True}])['memory']['episode_id'] == eid
    assert recover(mem, 'other', [{'subject': 'gate'}])['status'] == 'NOT_FOUND'


def test_no_cross_episode_join(lab):
    mem, _ = lab
    add(mem, [('gate', 'enables', 'passage', False)])
    add(mem, [('motor', 'has_part', 'rotor', False)])
    assert recover(mem, 'lab', [{'subject': 'gate'}, {'object': 'rotor'}])['status'] == 'NOT_FOUND'


def test_saturated_anchor(lab):
    mem, _ = lab
    for i in range(32):
        eid = add(mem, [('gate', 'has_part', f'part:{i}', False)])
    assert recover(mem, 'lab', [{'subject': 'gate'}])['status'] == 'SEARCH_INCOMPLETE'
    assert recover(mem, 'lab', [{'subject': 'gate', 'object': 'part:31'}])['memory']['episode_id'] == eid


def test_corrupt_source(lab):
    mem, _ = lab
    add(mem, [('gate', 'enables', 'passage', False)])
    with sqlite3.connect(mem.db_path) as con:
        con.execute("UPDATE hmem_concept_sources SET compressed = X'00'")
    assert recover(mem, 'lab', [{'subject': 'gate'}])['status'] == 'EVIDENCE_UNAVAILABLE'


def test_deleted_episode(lab):
    mem, _ = lab
    eid = add(mem, [('gate', 'enables', 'passage', False)])
    mem._conn.execute('DELETE FROM hmem_nodes WHERE node_id=?', (eid,))
    assert recover(mem, 'lab', [{'subject': 'gate'}])['status'] == 'EVIDENCE_UNAVAILABLE'


def test_visual_not_available(lab):
    mem, _ = lab
    add(mem, [('gate', 'enables', 'passage', False)])
    r = recover(mem, 'lab', [{'subject': 'gate'}], visual=True)
    assert r['memory']['visual']['status'] == 'UNAVAILABLE'
    assert r['memory']['audio']['status'] == 'NOT_IMPLEMENTED'


def test_invalid_cues(lab):
    mem, _ = lab
    for cue in ([], [{'predicate': 'enables'}], [{'subject': 'gate', 'negative': 0}], [{'subject': ''}]):
        with pytest.raises(ValueError):
            recover(mem, 'lab', cue)
