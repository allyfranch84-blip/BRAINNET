"""Synthetic independent labels, exact anchors, lexical FHRR and real SQLite."""
import sqlite3
import pytest
from test_cue_probe import lab, add
from cue_probe import recover
from pattern_probe import propose
from hmem_engine import HMemEngine
from hyperdimensional import FHRRHyperdimensionalEngine


def query(mem, vsa, hint, **kwargs):
    args = dict(anchor_role='subject', anchor='machine', predicate='has_part', negative=False)
    args.update(kwargs)
    return propose(mem, 'lab', hint=hint, vsa=vsa, **args)


# Separate calibration vocabulary: hing/hinge, valv/valve/valving, rot/rotor,
# dobradi/dobradica/dobradinha. Fixed cutoffs from probe, not holdout fitting.
@pytest.mark.parametrize('hint,expected,competitor', [
    ('engrenag', 'engrenagem', 'eixo'),
    ('capacito', 'capacitor', 'resistor'),
    ('rolament', 'rolamento', 'parafuso'),
    ('piston', 'pistons', 'cylinder'),
])
def test_held_out_lexical_candidates(lab, hint, expected, competitor):
    mem, vsa = lab
    eid = add(mem, [('machine', 'has_part', expected, False)])
    add(mem, [('machine', 'has_part', competitor, False)])
    r = query(mem, vsa, hint)
    assert r['status'] == 'CANDIDATE_ONLY'
    assert r['candidates'][0]['episode_id'] == eid
    assert not r['identity_verified'] and not r['facts_verified'] and not r['execution_authorized']
    assert not r['candidates'][0]['exact_hint']
    assert recover(mem, 'lab', [{'subject': 'machine', 'object': hint}])['status'] == 'NOT_FOUND'


def test_confusable_labels(lab):
    mem, vsa = lab
    add(mem, [('machine', 'has_part', 'transmissao', False)])
    add(mem, [('machine', 'has_part', 'transmissor', False)])
    r = query(mem, vsa, 'transmiss')
    assert r['status'] == 'AMBIGUOUS' and len(r['candidates']) == 2
    assert not r['identity_verified']


def test_identical_relation_different_episodes(lab):
    mem, vsa = lab
    a = add(mem, [('machine', 'has_part', 'capacitor', False)])
    b = add(mem, [('machine', 'has_part', 'capacitor', False)])
    r = query(mem, vsa, 'capacitor')
    assert r['status'] == 'AMBIGUOUS'
    assert {c['episode_id'] for c in r['candidates']} == {a, b}


def test_wrong_direction_predicate_polarity_scope(lab):
    mem, vsa = lab
    add(mem, [('capacitor', 'has_part', 'machine', False)])
    add(mem, [('machine', 'enables', 'capacitor', False)])
    add(mem, [('machine', 'has_part', 'capacitor', True)])
    add(mem, [('machine', 'has_part', 'capacitor', False)], 'private')
    assert query(mem, vsa, 'capacitor')['status'] == 'ABSTAIN'
    assert query(mem, vsa, 'capacitor', anchor='missing')['status'] == 'ABSTAIN'


def test_unknown_hint_and_missing_anchor(lab):
    mem, vsa = lab
    add(mem, [('machine', 'has_part', 'capacitor', False)])
    assert query(mem, vsa, 'flamingo')['status'] == 'ABSTAIN'
    assert query(mem, vsa, 'capacitor', anchor='machin')['status'] == 'ABSTAIN'


def test_conflict_across_sources(lab):
    mem, vsa = lab
    add(mem, [('machine', 'has_part', 'capacitor', False)])
    add(mem, [('machine', 'has_part', 'capacitor', True)])
    assert query(mem, vsa, 'capacito')['status'] == 'CONFLICT'


def test_integrity_and_scope(lab):
    mem, vsa = lab
    eid = add(mem, [('machine', 'has_part', 'capacitor', False)])
    before = list(mem._conn.iterdump())
    assert query(mem, vsa, 'capacito')['status'] == 'CANDIDATE_ONLY'
    assert before == list(mem._conn.iterdump())
    mem._conn.execute('DELETE FROM hmem_nodes WHERE node_id=?', (eid,))
    assert query(mem, vsa, 'capacito')['status'] == 'EVIDENCE_UNAVAILABLE'


def test_corrupt_source(lab):
    mem, vsa = lab
    add(mem, [('machine', 'has_part', 'capacitor', False)])
    with sqlite3.connect(mem.db_path) as con:
        con.execute("UPDATE hmem_concept_sources SET compressed=X'00'")
    assert query(mem, vsa, 'capacito')['status'] == 'EVIDENCE_UNAVAILABLE'


def test_saturation(lab):
    mem, vsa = lab
    for i in range(32):
        add(mem, [('machine', 'has_part', f'part:{i}', False)])
    assert query(mem, vsa, 'part:31')['status'] == 'SEARCH_INCOMPLETE'


def test_object_anchor_reopen(lab):
    mem, vsa = lab
    eid = add(mem, [('capacitor', 'part_of', 'machine', False)])
    path = mem.db_path
    mem._conn.close()
    new = HMemEngine(FHRRHyperdimensionalEngine(dimension=10000), path)
    try:
        r = query(new, new.vsa, 'capacito', anchor_role='object', predicate='part_of')
        assert r['status'] == 'CANDIDATE_ONLY' and r['candidates'][0]['episode_id'] == eid
    finally:
        new._conn.close()


@pytest.mark.parametrize('overrides', [dict(anchor_role='predicate'), dict(negative=0),
    dict(threshold=0), dict(margin=float('nan')), dict(predicate='unknown'), dict(anchor='')])
def test_policy_guard(lab, overrides):
    mem, vsa = lab
    with pytest.raises(ValueError):
        query(mem, vsa, 'capacito', **overrides)
