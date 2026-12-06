"""Synthetic category transfer with actual H-MEM and SQLite methods."""
from abstract_understanding import Relation, Observation, Proposal
from reconstructive_probe import remember, recall
from gap_probe import complete_gap
from test_cue_probe import lab, add
import pytest


def target(mem, triples=None):
    eid = mem.record_episodic_node('fixture', {}, 'text-only', 'lab')
    if triples is None:
        triples = [('tree:instance', 'is_a', 'tree', False)]
    pairs = [(Proposal(Relation(a, p, b, 'lab', n), Observation('visual', eid)), str((a,p,b,n)))
             for a,p,b,n in triples]
    return eid, remember(mem, 'lab', eid, pairs)


def run(mem, eid, receipt, predicate='has_part'):
    return complete_gap(mem, 'lab', eid, receipt, 'tree:instance', predicate)


def test_inference_separate_and_read_only(lab):
    mem, _ = lab
    eid, r = target(mem)
    source = add(mem, [('tree', 'has_part', 'root', False)])
    before = list(mem._conn.iterdump())
    out = run(mem, eid, r)
    assert out['status'] == 'HYPOTHESES_AVAILABLE'
    assert out['remembered'] == recall(mem, 'lab', eid, r)
    h, = out['hypotheses']
    assert h['object'] == 'root' and h['subject'] == 'tree:instance'
    assert h['status'] == 'INFERRED_HYPOTHESIS' and not h['facts_verified'] and not h['execution_authorized']
    assert h['source_evidence'][0]['episode_id'] == source
    assert h['category_evidence'][0]['origin'] == eid
    assert before == list(mem._conn.iterdump())


def test_existing_slot_including_negative(lab):
    mem, _ = lab
    eid, r = target(mem, [('tree:instance', 'is_a', 'tree', False), ('tree:instance', 'has_part', 'root', True)])
    add(mem, [('tree', 'has_part', 'root', False)])
    assert run(mem, eid, r)['status'] == 'SLOT_ALREADY_REPRESENTED'


def test_conflicting_sources(lab):
    mem, _ = lab
    eid, r = target(mem)
    add(mem, [('tree', 'has_part', 'root', False)])
    add(mem, [('tree', 'has_part', 'root', True)])
    out = run(mem, eid, r)
    assert out['status'] == 'CONFLICT' and not out['hypotheses']
    assert len(out['conflicts'][0]['support']) == len(out['conflicts'][0]['opposition']) == 1


def test_wrong_scope_and_direction(lab):
    mem, _ = lab
    eid, r = target(mem)
    add(mem, [('tree', 'has_part', 'root', False)], 'private')
    add(mem, [('root', 'has_part', 'tree', False)])
    assert run(mem, eid, r)['status'] == 'ABSTAIN'


def test_ambiguous_category(lab):
    mem, _ = lab
    eid, r = target(mem, [('tree:instance', 'is_a', 'tree', False), ('tree:instance', 'is_a', 'model', False)])
    add(mem, [('tree', 'has_part', 'root', False)])
    assert run(mem, eid, r)['status'] == 'ABSTAIN'


def test_no_causal_transfer(lab):
    mem, _ = lab
    eid, r = target(mem)
    with pytest.raises(ValueError, match='INVALID_SLOT'):
        run(mem, eid, r, 'causes')


def test_deleted_source(lab):
    mem, _ = lab
    eid, r = target(mem)
    source = add(mem, [('tree', 'has_part', 'root', False)])
    mem._conn.execute('DELETE FROM hmem_nodes WHERE node_id=?', (source,))
    assert run(mem, eid, r)['status'] == 'EVIDENCE_UNAVAILABLE'


def test_saturation(lab):
    mem, _ = lab
    eid, r = target(mem)
    for i in range(32):
        add(mem, [('tree', 'has_part', f'part:{i}', False)])
    assert run(mem, eid, r)['status'] == 'SEARCH_INCOMPLETE'
