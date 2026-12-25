"""Read-only specialist routing. Hints never authorize tools or file writes."""
import unicodedata
from datetime import datetime, timezone
from model_role import unique_named_rows, generation_candidates

CODERS = ('qwen2.5-coder:3b', 'qwen2.5-coder:7b')


def coding_hint(question):
    """Conservative domain hint, not a semantic parser or execution intent."""
    if not isinstance(question, str) or question.lstrip().startswith('/'):
        return False
    text = ''.join(c for c in unicodedata.normalize('NFKD', question.casefold())
                   if not unicodedata.combining(c))
    words = set(''.join(c if c.isalnum() else ' ' for c in text).split())
    ordered=''.join(c if c.isalnum() else ' ' for c in text).split()
    # Creation of a web project is a coding domain even if the person says
    # only "faz um site de vendas" and never names a programming language.
    if (ordered and ordered[0] in {'faca','faz','crie','criar','implemente','desenvolva','construa','monte','gere'}
            and (words & {'site','website','web','landing'} or {'loja','virtual'}.issubset(words) or {'loja','online'}.issubset(words))):
        return True
    languages = {'python', 'rust', 'javascript', 'typescript', 'sql', 'java', 'powershell'}
    structures = {'codigo', 'funcao', 'classe', 'algoritmo', 'script', 'programa',
                  'programacao', 'teste', 'testes', 'api', 'compilador', 'bug', 'debug'}
    return bool(('```' in text and words & (languages | structures)) or
                (words & languages and words & structures) or
                (words & {'codigo', 'programacao', 'algoritmo', 'script'} and
                 words & {'implemente', 'implementar', 'escreva', 'corrija', 'refatore', 'depure', 'crie'}))


def resident_inventory(payload, *, now=None):
    """Reported allocations, not OS residency or proof of future availability.

    Expired/conflicting observations cannot influence the resident preference.
    Older servers without an expiry retain the existing snapshot semantics.
    """
    rows = payload.get('models', []) if isinstance(payload, dict) else []
    now = datetime.now(timezone.utc) if now is None else now
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('timezone-aware observation time required')
    result = {}
    for name,row in unique_named_rows(rows,fallback_model=True).items():
        other = row.get('model')
        if other is not None and other != name:
            continue
        if 'expires_at' in row:
            expires = row['expires_at']
            try:
                if not isinstance(expires,str):
                    raise ValueError('invalid expiration')
                expiry = datetime.fromisoformat(expires.replace('Z','+00:00'))
                if expiry.tzinfo is None or expiry.utcoffset() is None or expiry <= now:
                    continue
            except (ValueError,TypeError,OverflowError):
                continue
        size, gpu = row.get('size'), row.get('size_vram')
        if (type(size) is not int or type(gpu) is not int or
                not 0 <= gpu <= size or size == 0):
            continue
        ctx = row.get('context_length')
        result[name] = {'reported_bytes': size, 'vram_bytes': gpu,
                        'non_vram_bytes': size - gpu,
                        'placement': 'GPU' if gpu == size else 'CPU' if gpu == 0 else 'HYBRID',
                        'context_tokens': ctx if type(ctx) is int and ctx > 0 else None}
    return result


def choose_coder(models, effort, residents, context_tokens):
    """Prefer small coder; balanced can reuse an adequate loaded coder."""
    available = generation_candidates(models)
    order = CODERS[::-1] if effort == 'DEEP' else CODERS
    if (effort == 'BALANCED' and type(context_tokens) is int and context_tokens>0
            and isinstance(residents,dict)):
        for name in order:
            row = residents.get(name)
            if not isinstance(row,dict):
                continue
            context = row.get('context_tokens')
            if (name in available and row.get('placement') in ('GPU', 'HYBRID') and
                    type(context) is int and context >= context_tokens):
                return name
    return next((name for name in order if name in available), None)
