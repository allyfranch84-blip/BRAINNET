"""Existing memory, plan, authority and readback: synthetic adapters only."""
import json
import threading
from types import SimpleNamespace

import pytest
import moac_taught_relations as taught
from moac_conceptual_memory import ConceptualIndex
from browser_task_plan import propose, resume
from browser_composer_goal import write_text_to_focused_field
from execution_authority import authorization_scope, require_action_allowed
from test_memory_consumer_cut import acquire
from test_memory_context_cut import context_lab, REF


@pytest.mark.parametrize('mode', ['verified', 'bad_readback', 'occupied', 'no_authority', 'revoked'])
def test_memory_to_bounded_effect(context_lab, mode):
    path, snapshot, browser, _ = context_lab
    index = ConceptualIndex(path)
    acquire(index, reference=REF)
    unit, = index.query(taught.SCOPE, 'compositor sintético', role='subject')
    before = path.read_bytes()
    calls = []
    composed = []
    editor = ['EXISTENTE' if mode == 'occupied' else '']
    token = threading.Event()
    field = {'id': 1, 'box': [0, 0, 200, 40]}

    def infer(prompt, **kwargs):
        candidates = json.loads(prompt.split('Estado e solicitação: ', 1)[1])['state']['shared_context']['concept_candidates']
        assert candidates[0]['evidence_id'] == unit['unit_id']
        assert not candidates[0]['facts_verified']
        # Fixed output; no claim of neural inference or use of the candidate.
        return SimpleNamespace(text=json.dumps({'route': 'web', 'recipient': '',
            'steps': [{'op': 'write', 'value': 'MARCADOR'}]}), finish_reason='stop')

    def operation(host, context, kind, *, budget, data=None):
        calls.append(kind)
        if kind == 'field_active':
            return dict(ok=True, status='OBSERVED', focused=True, field=field,
                        empty=not editor[0], editor_state='DRAFT_PRESENT' if editor[0] else 'EMPTY')
        if kind == 'field_write':
            require_action_allowed('BROWSER_NAVIGATE')
            editor[0] = data['text']
            return dict(ok=True, status='OBSERVED', field_match=True, written=True)
        if kind == 'field_verify':
            if mode == 'revoked':
                token.set()
            return dict(ok=True, status='OBSERVED', field_match=True, focused=True,
                        exact=mode != 'bad_readback' and editor[0] == data['text'], field=field)
        pytest.fail('unexpected operation: ' + kind)

    def adapter(text, *, typed):
        assert typed['op'] == 'write'
        return write_text_to_focused_field(None, typed['expected_context'], typed['value'],
            budget=budget, operation=operation, on_composed=lambda row, text: composed.append(text))

    bridge = SimpleNamespace(_active_workspace_chat='fixture', _budgeted_conversation=infer,
        _kernel=SimpleNamespace(perceptual_present=SimpleNamespace(snapshot=lambda: snapshot)),
        _situated_web_request=adapter)
    budget = SimpleNamespace(check_active=lambda: None)
    result = propose(bridge, 'Escreva MARCADOR no compositor sintético.', budget, browser)
    assert result['status'] == 'PLAN_PROPOSED' and not result['dispatched'] and not calls
    if mode == 'no_authority':
        with pytest.raises(PermissionError):
            resume(bridge, browser, budget)
        assert not calls and not composed
    else:
        with authorization_scope(token):
            result = resume(bridge, browser, budget)
        assert not result['goal_verified']
        receipt, = result['task_plan']['receipts']
        if mode == 'verified':
            assert result['status'] == 'PLAN_COMPLETED'
            assert receipt['draft_readback_verified'] is True
            assert composed == ['MARCADOR']
        elif mode == 'revoked':
            assert result['status'] == 'PARTIAL' and receipt['draft_readback_verified'] is True
            assert composed == ['MARCADOR']  # readback predates resume's final authority check
        else:
            assert result['status'] == 'PARTIAL' and receipt['draft_readback_verified'] is False
            assert not composed
        assert calls == (['field_active'] if mode == 'occupied' else
                         ['field_active', 'field_write', 'field_verify'])
    assert resume(bridge, browser, budget)['status'] == 'TARGET_REQUIRED'
    assert path.read_bytes() == before
    # The existing path has no automatic retention into this ConceptualIndex.
    assert index.query(taught.SCOPE, 'compositor sintético', role='subject')[0]['unit_id'] == unit['unit_id']
