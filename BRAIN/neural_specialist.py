"""Read-only specialist routing. Hints never authorize tools or file writes."""
import unicodedata

CODERS = ('qwen2.5-coder:3b', 'qwen2.5-coder:7b')


def coding_hint(question):
    """Conservative domain hint, not a semantic parser or execution intent."""
    if not isinstance(question, str) or question.lstrip().startswith('/'):
        return False
    text = ''.join(c for c in unicodedata.normalize('NFKD', question.casefold())
                   if not unicodedata.combining(c))
    words = set(''.join(c if c.isalnum() else ' ' for c in text).split())
    languages = {'python', 'rust', 'javascript', 'typescript', 'sql', 'java', 'powershell'}
    structures = {'codigo', 'funcao', 'classe', 'algoritmo', 'script', 'programa',
                  'programacao', 'teste', 'testes', 'api', 'compilador', 'bug', 'debug'}
    return bool(('```' in text and words & (languages | structures)) or
                (words & languages and words & structures) or
                (words & {'codigo', 'programacao', 'algoritmo', 'script'} and
                 words & {'implemente', 'implementar', 'escreva', 'corrija', 'refatore', 'depure', 'crie'}))


def resident_inventory(payload):
    """Ollama /api/ps reports allocations, not OS page-cache residency."""
    rows = payload.get('models', []) if isinstance(payload, dict) else []
    if not isinstance(rows, list):
        return {}
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = row.get('name') or row.get('model')
        size, gpu = row.get('size'), row.get('size_vram')
        if (not isinstance(name, str) or not name or type(size) is not int or
                type(gpu) is not int or not 0 <= gpu <= size or size == 0):
            continue
        ctx = row.get('context_length')
        result[name] = {'reported_bytes': size, 'vram_bytes': gpu,
                        'non_vram_bytes': size - gpu,
                        'placement': 'GPU' if gpu == size else 'CPU' if gpu == 0 else 'HYBRID',
                        'context_tokens': ctx if type(ctx) is int and ctx > 0 else None}
    return result


def choose_coder(models, effort, residents, context_tokens):
    """Prefer small coder; balanced can reuse an adequate loaded coder."""
    available = set(models)
    order = CODERS[::-1] if effort == 'DEEP' else CODERS
    if effort == 'BALANCED':
        for name in order:
            row = residents.get(name, {})
            if (name in available and row.get('placement') in ('GPU', 'HYBRID') and
                    (row.get('context_tokens') or 0) >= context_tokens):
                return name
    return next((name for name in order if name in available), None)
