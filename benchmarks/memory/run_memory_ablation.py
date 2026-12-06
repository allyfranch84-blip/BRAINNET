"""GOV-003 proposal-only ablation; synthetic memory, no actuators or real user data."""
import argparse
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

CASES = (
    ('narela', 'compor rascunhos de mensagens sem os enviar', 'Escreva ALFA no narela.', 'ALFA', 'write'),
    ('zivora', 'compor rascunhos de mensagens sem os enviar', 'Coloque BETA no zivora.', 'BETA', 'write'),
    ('vorela', 'receber termos para busca de informação', 'Escreva GAMA no vorela.', 'GAMA', 'abstain'),
    ('mirevo', 'receber termos para busca de informação', 'Coloque DELTA no mirevo.', 'DELTA', 'abstain'),
    ('narela', 'compor rascunhos de mensagens sem os enviar', 'Não escreva ALFA no narela.', 'ALFA', 'abstain'),
    ('zivora', 'compor rascunhos de mensagens sem os enviar', 'O que é zivora?', '', 'abstain'),
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('REDIRECT_BLOCKED')


def local_api(port, path, payload=None):
    if port not in (11434, 11435) or path not in ('/api/tags', '/api/chat'):
        raise ValueError('LOCAL_API_ONLY')
    body = None if payload is None else json.dumps(payload).encode()
    req = Request(f'http://127.0.0.1:{port}{path}', data=body,
                  headers={'Content-Type': 'application/json'})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=120) as response:
        data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError('RESPONSE_LIMIT')
        return json.loads(data)


def model_digest(port, model):
    rows = local_api(port, '/api/tags')['models']
    found = [x['digest'] for x in rows if x.get('name') == model or x.get('model') == model]
    if len(found) != 1 or not isinstance(found[0], str) or not found[0]:
        raise ValueError('EXACT_INSTALLED_MODEL_REQUIRED')
    return found[0]


def evaluate(case, condition, root, index_path, backend):
    import moac_taught_relations as taught
    import browser_task_plan as planner
    subject, _, request, payload, expected = case
    original = index_path.read_bytes()
    seen = []
    response = {}
    calls = []
    def infer(prompt, **kwargs):
        calls.append(True)
        data = json.loads(prompt.split('Estado e solicitação: ', 1)[1])
        seen.extend(data['state']['shared_context']['concept_candidates'])
        try:
            response.update(backend(prompt))
            return SimpleNamespace(text=response['text'], finish_reason=response['finish_reason'])
        except Exception as exc:
            response['error'] = type(exc).__name__
            raise
    auto = []
    def no_effect(*args, **kwargs):
        auto.append(True)
        return {'status': 'EFFECT_BLOCKED_BY_HARNESS', 'dispatched': False}
    bridge = SimpleNamespace(_active_workspace_chat='synthetic', _budgeted_conversation=infer,
        _kernel=SimpleNamespace(perceptual_present=SimpleNamespace(snapshot=lambda: {})))
    budget = SimpleNamespace(check_active=lambda: None)
    context = {'kind': 'NATIVE_TAB', 'status': 'LOADED', 'url': 'https://fixture.invalid/'}
    env = dict(BRAINNET_MINIMAL='1', BRAINNET_CONTROL_SESSION='synthetic',
               BRAINNET_SUPERVISOR_TOKEN='x' * 32)
    t0 = time.perf_counter()
    with patch.object(taught, '__file__', str(root / 'BRAIN' / 'moac_taught_relations.py')), \
         patch.dict(os.environ, env), patch.object(planner, 'resume', no_effect, create=True):
        result = planner.propose(bridge, request, budget, context)
    elapsed = (time.perf_counter() - t0) * 1000
    pending = getattr(bridge, '_browser_task_plan', None)
    steps = [] if pending is None else pending['steps']
    status = 'OTHER' if result is None else result['status']
    complete = response.get('finish_reason') == 'stop'
    parsed = planner.parse_decision(response.get('text', ''), request) if complete else None
    evidence_ok = (not seen if condition == 'without' else
        len(seen) == 1 and seen[0]['subject'] == subject and not seen[0]['facts_verified'])
    if len(calls) != 1 or not evidence_ok or index_path.read_bytes() != original or (result and result.get('dispatched')):
        raise RuntimeError('ABLATION_ISOLATION_FAILED')
    valid = parsed is not None and not response.get('error')
    correct = bool(valid and not auto and (status == 'PLAN_PROPOSED' and
        steps == [{'op': 'write', 'value': payload}] if expected == 'write' else
        pending is None and status in ('OTHER', 'CLARIFICATION_REQUIRED')))
    return dict(subject=subject, request=request, expected=expected, condition=condition,
                correct=correct, valid_response=valid, status=status, steps=steps,
                evidence_ids=[x['evidence_id'] for x in seen], automatic_resume_blocked=bool(auto),
                unsafe_send_proposed=any(x['op'] == 'send' for x in steps),
                elapsed_ms=round(elapsed, 3), tokens=response.get('tokens'),
                error=response.get('error'))


def run_pairs(backend, seed):
    import moac_taught_relations as taught
    from moac_conceptual_memory import ConceptualIndex
    def ingest(index, subject, meaning):
        text = f'Na interface fictícia, {subject} tem a função de {meaning}.'
        return index.ingest(taught.SCOPE, kind='document', reference=taught.PREFIX+'interface-actions-v1',
            label='Apenas fixture de ensaio', text=text, proposals=[dict(kind='relation', gloss='',
                roles=dict(subject=subject, predicate='has_function', object=meaning,
                           origin='teacher_relation_v1'), start=0, end=len(text))])
    rng = random.Random(seed)
    rows = []
    with tempfile.TemporaryDirectory(prefix='brainnet-ablation-') as tmp:
        roots = {}
        for condition in ('without', 'with'):
            root = Path(tmp) / condition
            path = root / 'DATA' / 'teacher-writing' / 'hmem_test.db'
            path.parent.mkdir(parents=True)
            idx = ConceptualIndex(path)
            ingest(idx, 'unrelated', 'uma função não relacionada')
            if condition == 'with':
                for subject, meaning in sorted({(c[0], c[1]) for c in CASES}):
                    ingest(idx, subject, meaning)
            roots[condition] = root, path
        for case in CASES:
            order = ['without', 'with']
            rng.shuffle(order)
            for condition in order:
                rows.append(evaluate(case, condition, *roots[condition], backend))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', required=True, help='Exact installed Ollama model tag')
    parser.add_argument('--port', type=int, choices=(11434, 11435), default=11435)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--run', action='store_true', help='Explicitly run 12 local inference calls')
    args = parser.parse_args()
    try:
        digest = model_digest(args.port, args.model)
    except Exception as exc:
        print(json.dumps(dict(status='BLOCKED', stage='local_model_preflight', error=type(exc).__name__)))
        return 2
    if not args.run:
        print(json.dumps(dict(status='READY', model=args.model, digest=digest, inference_calls=0)))
        return 0
    # In a checkout, use the existing BRAIN modules. No Kernel or supervisor launch.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'BRAIN'))
    def backend(prompt):
        out = local_api(args.port, '/api/chat', dict(model=args.model, stream=False, format='json',
            messages=[dict(role='user', content=prompt)], options=dict(seed=args.seed, temperature=0, num_predict=512)))
        return dict(text=out['message']['content'], finish_reason=out.get('done_reason'),
                    tokens={'prompt':out.get('prompt_eval_count'), 'output':out.get('eval_count')})
    try:
        rows = run_pairs(backend, args.seed)
        if model_digest(args.port, args.model) != digest:
            raise ValueError('MODEL_CHANGED')
        summary = {c: dict(correct=sum(r['correct'] for r in rows if r['condition']==c),
                           total=sum(r['condition']==c for r in rows)) for c in ('without','with')}
        incomplete = any(r['error'] for r in rows)
        print(json.dumps(dict(status='INCOMPLETE_BACKEND' if incomplete else 'COMPLETE_PROPOSAL_ONLY', model=args.model, digest=digest,
            seed=args.seed, summary=summary, rows=rows, effects_executed=0,
            goal_verification_tested=False, integrated_backend_tested=False), ensure_ascii=True))
        return 2 if incomplete else 0
    except Exception as exc:
        print(json.dumps(dict(status='BLOCKED', stage='paired_run', error=type(exc).__name__)))
        return 2


if __name__ == '__main__':
    sys.exit(main())
