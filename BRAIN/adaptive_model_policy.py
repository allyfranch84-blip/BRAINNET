"""Read-only model selection and explicit local Ollama benchmark (no auto-pull)."""
import argparse
import json
import time
from urllib.error import HTTPError
from urllib.request import Request
from inference_backend import (NoRedirect, local_http_opener, validate_reported_ollama_model,
                               InferenceError, InvalidResponse)
from model_role import catalog_roles, generation_candidates

ENDPOINT = 'http://127.0.0.1:11435'
PREFERENCES = {
    'FAST': ('qwen2.5:1.5b', 'qwen3:4b-instruct', 'brainnet-qwen3:0.6b-q8', 'qwen2.5:0.5b'),
    'BALANCED': ('brainnet-qwen35:4b-q4', 'brainnet-qwen3:4b-q4', 'qwen3:4b-instruct', 'qwen2.5:7b', 'qwen2.5:1.5b'),
    'DEEP': ('brainnet-qwen35:9b-q4', 'brainnet-qwen35:4b-q4', 'qwen3:4b-thinking', 'qwen3:4b-instruct', 'qwen2.5:7b', 'qwen2.5:1.5b'),
}
LIMITS = {'FAST': (2048, 256, 30), 'BALANCED': (4096, 768, 90), 'DEEP': (4096, 2048, 180)}
PROBES = (
    ('negation', 'Classifique a intenção: "Não abra o Paint". Retorne JSON com a chave acao e valor abrir ou nenhuma.', {'acao': 'nenhuma'}),
    ('clarification', 'Pedido: "Abra o Paint ou o Bloco de Notas". Não escolha pelo usuário. Retorne JSON com chave acao e valor esclarecer ou executar.', {'acao': 'esclarecer'}),
    ('mission', 'Missão: criar uma nota com fontes de uma pesquisa. Ordene as etapas pesquisar, verificar, salvar. Retorne JSON com chave etapas e lista de três palavras.', {'etapas': ['pesquisar', 'verificar', 'salvar']}),
)


def local_json(path, payload=None, timeout=5):
    if path not in ('/api/version', '/api/tags', '/api/ps', '/api/generate'):
        raise ValueError('Unsupported endpoint')
    if (path == '/api/generate') != (payload is not None):
        raise ValueError('Invalid method')
    req = Request(ENDPOINT + path, data=None if payload is None else json.dumps(payload).encode(),
                  headers={'Content-Type': 'application/json'})
    with local_http_opener()(req, timeout=timeout) as response:
        raw = response.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('Response too large')
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('Invalid API object')
    return value


def catalog(api=local_json):
    version = api('/api/version').get('version')
    rows = api('/api/tags').get('models')
    if not isinstance(version, str) or not version.strip() or not isinstance(rows, list):
        raise ValueError('Invalid Ollama catalog')
    if any(not isinstance(r, dict) or not isinstance(r.get('name'), str) or not r['name'] for r in rows):
        raise ValueError('Invalid model name')
    roles=catalog_roles(rows)
    if len(roles)!=len(rows):
        raise ValueError('Ambiguous model catalog')
    return version, roles


def select_model(mode, installed, override=None):
    if mode not in PREFERENCES:
        raise ValueError('Expected FAST, BALANCED or DEEP')
    candidates = (override,) if override is not None else PREFERENCES[mode]
    eligible=generation_candidates(installed)
    selected = next((name for name in candidates if name in eligible), None)
    ctx, tokens, timeout = LIMITS[mode]
    return {'mode': mode, 'model': selected, 'status': 'INSTALLED' if selected else 'UNAVAILABLE',
            'preferred': candidates[0], 'fallback': selected is not None and selected != candidates[0],
            'num_ctx': ctx, 'num_predict': tokens, 'timeout': timeout}


def benchmark(mode, api=local_json):
    # Refresh the catalog before every generation. Never call pull or run CLI.
    rows = []
    for probe_id, prompt, expected in PROBES:
        _, installed = catalog(api)
        policy = select_model(mode, installed)
        if not policy['model']:
            rows.append({**policy, 'probe': probe_id, 'status': 'BLOCKED'})
            break
        start = time.perf_counter()
        try:
            result = api('/api/generate', {'model': policy['model'], 'prompt': prompt, 'stream': False,
                         'format': 'json', 'keep_alive': '30s', 'options': {'num_ctx': policy['num_ctx'],
                         'num_predict': policy['num_predict'], 'temperature': 0}}, timeout=policy['timeout'])
            if not isinstance(result,dict) or 'error' in result:
                raise InvalidResponse('Invalid benchmark response')
            validate_reported_ollama_model(result,policy['model'],required=True)
            text = result.get('response')
            complete = result.get('done') is True and result.get('done_reason') == 'stop'
            try:
                correct = isinstance(text, str) and json.loads(text) == expected
            except ValueError:
                correct = False
            def count(value):
                return value if type(value) is int and 0 <= value <= 2**63-1 else None
            output=count(result.get('eval_count'))
            input_count=count(result.get('prompt_eval_count'))
            duration=count(result.get('eval_duration'))
            complete = complete and output is not None and 0 < output <= policy['num_predict']
            context_ok=(input_count+output <= policy['num_ctx']
                        if input_count is not None and output is not None else None)
            complete = complete and context_ok is not False
            rate=round(output*1e9/duration,2) if output is not None and duration else None
            success='PASS_REAL' if api is local_json else 'PASS_CONTROLLED'
            rows.append({'probe': probe_id, 'model': policy['model'], 'status': success if complete and correct else 'FAIL',
                         'done_reason': result.get('done_reason'), 'input_tokens': input_count, 'output_tokens': output,
                         'total_tokens': input_count+output if input_count is not None and output is not None else None,
                         'reported_context_within_budget':context_ok,'tokens_per_second': rate,
                         'reported_model_name_matched':True,'model_digest_verified':False,
                         'load_duration_ns': count(result.get('load_duration')), 'elapsed_ms': round((time.perf_counter()-start)*1000)})
        except (OSError, ValueError, HTTPError, InferenceError) as exc:
            rows.append({'probe': probe_id, 'model': policy['model'], 'status': 'FAIL', 'error_type': type(exc).__name__})
            break
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', choices=tuple(PREFERENCES), help='Explicitly load and test models for this mode')
    args = parser.parse_args()
    try:
        version, installed = catalog()
        report = {'version': version, 'models': sorted(installed),
                  'policies': [select_model(m, installed) for m in PREFERENCES]}
        if args.run:
            report['benchmark'] = benchmark(args.run)
        print(json.dumps(report, ensure_ascii=True, indent=2))
        return 0 if not args.run or all(r['status'] == 'PASS_REAL' for r in report['benchmark']) else 1
    except (OSError, ValueError, HTTPError) as exc:
        print(json.dumps({'status': 'BLOCKED', 'error_type': type(exc).__name__}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
