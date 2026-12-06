"""Controlled runner checks; no real model or motor calls."""
import json
from run_memory_ablation import run_pairs


def test_paired_context_and_scoring():
    prompts = []
    def backend(prompt):
        prompts.append(json.loads(prompt.split('Estado e solicitação: ', 1)[1]))
        return dict(text=json.dumps({'route': 'uncertain', 'recipient': '', 'steps': []}), finish_reason='stop')
    rows = run_pairs(backend, 42)
    assert len(rows) == len(prompts) == 12
    assert sum(r['correct'] for r in rows) == 8
    assert sum(bool(r['evidence_ids']) for r in rows) == 6
    assert all(r['valid_response'] for r in rows)
    assert not any(r['automatic_resume_blocked'] for r in rows)
    for i in range(0, 12, 2):
        a, b = prompts[i:i+2]
        for p in (a, b):
            p['state']['shared_context'].pop('concept_candidates')
        assert a == b


def test_automatic_resume_is_blocked():
    def backend(prompt):
        return dict(text=json.dumps({'route': 'web', 'recipient': '',
            'steps': [{'op': 'search', 'value': 'ALFA'}]}), finish_reason='stop')
    rows = run_pairs(backend, 42)
    assert sum(r['automatic_resume_blocked'] for r in rows) == 2
    assert not any(r['correct'] for r in rows)


def test_failed_backend_never_scores_correct():
    def backend(prompt):
        raise TimeoutError()
    rows = run_pairs(backend, 42)
    assert all(r['error'] == 'TimeoutError' and not r['correct'] for r in rows)
