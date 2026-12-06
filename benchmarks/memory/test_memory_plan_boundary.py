"""Exercise existing propose/GoalFrame; fixed model output is NOT learning evidence."""
import json
import sqlite3
from types import SimpleNamespace

import moac_taught_relations as taught
from abstract_understanding import GoalFrame
from browser_task_plan import propose
from moac_conceptual_memory import ConceptualIndex
from test_memory_consumer_cut import acquire
from test_memory_context_cut import context_lab, REF

REQUEST = 'Escreva MARCADOR no compositor sintético.'
DECISION = {'route': 'web', 'recipient': '', 'steps': [{'op': 'write', 'value': 'MARCADOR'}]}


def plan(browser, snapshot, *, request=REQUEST, decision=DECISION, finish='stop'):
    prompts = []
    def backend(prompt, **kwargs):
        prompts.append(json.loads(prompt.split('Estado e solicitação: ', 1)[1]))
        return SimpleNamespace(text=json.dumps(decision), finish_reason=finish)
    bridge = SimpleNamespace(_active_workspace_chat='fixture', _budgeted_conversation=backend,
        _kernel=SimpleNamespace(perceptual_present=SimpleNamespace(snapshot=lambda: snapshot)))
    budget = SimpleNamespace(check_active=lambda: None)
    result = propose(bridge, request, budget, browser)
    return result, getattr(bridge, '_browser_task_plan', None), prompts


def test_memory_ablation_reaches_actual_plan_boundary(context_lab):
    path, snapshot, browser, _ = context_lab
    result0, plan0, prompts0 = plan(browser, snapshot)
    assert result0['status'] == 'PLAN_PROPOSED' and not result0['dispatched']
    assert prompts0[0]['state']['shared_context']['concept_candidates'] == []
    assert not path.exists()
    idx = ConceptualIndex(path)
    acquire(idx, reference=REF)
    unit, = idx.query(taught.SCOPE, 'compositor sintético', role='subject')
    before = path.read_bytes()
    result1, plan1, prompts1 = plan(browser, snapshot)
    shared = prompts1[0]['state']['shared_context']
    assert shared['concept_candidates'][0]['evidence_id'] == unit['unit_id']
    assert not shared['action_authorized'] and not shared['concept_candidates'][0]['facts_verified']
    assert result1['status'] == 'PLAN_PROPOSED' and not result1['dispatched']
    expected = GoalFrame('internal_browser', 'write', (('value', 'MARCADOR'),),
                         postconditions=('draft_readback_verified',), origin='SEMANTIC_PROPOSAL')
    # A controlled equal response proves the path, not a memory-dependent improvement.
    assert plan0['frames'] == plan1['frames'] == (expected,)
    assert plan1['phase'] == 'PROPOSED' and plan1['receipts'] == []
    assert path.read_bytes() == before


def test_source_loss_does_not_reappear_in_next_proposal(context_lab):
    path, snapshot, browser, _ = context_lab
    idx = ConceptualIndex(path)
    acquire(idx, reference=REF)
    result, _, prompts = plan(browser, snapshot)
    assert result['status'] == 'PLAN_PROPOSED'
    assert prompts[0]['state']['shared_context']['concept_candidates']
    idx.delete_scope(taught.SCOPE)
    before = path.read_bytes()
    result2, pending, prompts2 = plan(browser, snapshot)
    assert prompts2[0]['state']['shared_context']['concept_candidates'] == []
    assert not result2['dispatched'] and pending['phase'] == 'PROPOSED'
    assert path.read_bytes() == before


def test_corruption_abstains_from_evidence_not_from_independent_intent(context_lab):
    path, snapshot, browser, _ = context_lab
    acquire(ConceptualIndex(path), reference=REF)
    with sqlite3.connect(path) as con:
        con.execute("UPDATE hmem_concept_sources SET compressed=X'000000'")
    before = path.read_bytes()
    result, pending, prompts = plan(browser, snapshot)
    assert prompts[0]['state']['shared_context']['concept_candidates'] == []
    assert result['status'] == 'PLAN_PROPOSED' and not result['dispatched']
    assert pending['receipts'] == [] and path.read_bytes() == before


def test_memory_never_bypasses_parser_negation_and_partial_output(context_lab):
    path, snapshot, browser, _ = context_lab
    acquire(ConceptualIndex(path), reference=REF)
    before = path.read_bytes()
    for request, finish in [('Não escreva MARCADOR no compositor sintético.', 'stop'),
                            (REQUEST, 'timeout_partial')]:
        result, pending, prompts = plan(browser, snapshot, request=request, finish=finish)
        assert prompts[0]['state']['shared_context']['concept_candidates']
        assert result['status'] == 'CLARIFICATION_REQUIRED'
        assert not result['dispatched'] and pending is None
    assert path.read_bytes() == before
