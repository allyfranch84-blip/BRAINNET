"""Bounded Python project drafts for the local editor. Never executes code."""
import ast
import hashlib
import json
import unicodedata
import uuid
from pathlib import Path

from neural_specialist import coding_hint


def implementation_request(text):
    if not isinstance(text, str) or not 1 <= len(text) <= 3000 or not coding_hint(text):
        return False
    s = ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))
    words = ''.join(c if c.isalnum() else ' ' for c in s).split()
    # A conservative, read-only artifact hint; existing-file edits require
    # a selected source and the existing editor review flow.
    return bool(words and words[0] in {'implemente', 'crie', 'escreva', 'desenvolva'}
                and 'python' in words and not set(words) & {'arquivo', 'arquivos', 'existente', 'existentes', 'navegador', 'terminal', 'execute', 'executar', 'apague', 'substitua'})


def schema():
    return {'type': 'object', 'properties': {
        'module': {'type': 'string', 'maxLength': 12000},
        'tests': {'type': 'string', 'maxLength': 12000}},
        'required': ['module', 'tests'], 'additionalProperties': False}


def prompt(question):
    return ('Produza um projeto Python novo e independente, sem modificar arquivos existentes. '
            'Retorne JSON com module (codigo completo de solution.py) e tests (codigo completo de test_solution.py). '
            'Os testes devem importar de solution e usar unittest ou pytest, com asserts reais; '
            'inclua casos normais, limites e requisitos do pedido. Use biblioteca padrao quando possivel. '
            'Nao execute codigo, nao alegue testes executados, nao inclua Markdown. Pedido: '+json.dumps(question, ensure_ascii=False))


def parse(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('DUPLICATE_FIELD')
            result[key] = value
        return result
    value = json.loads(text, object_pairs_hook=unique)
    if not isinstance(value, dict) or set(value) != {'module', 'tests'}:
        raise ValueError('INVALID_PROJECT')
    files = []
    for key, name in [('module', 'solution.py'), ('tests', 'test_solution.py')]:
        code = value[key]
        if not isinstance(code, str) or not code.strip() or '\0' in code or len(code.encode()) > 12000:
            raise ValueError('INVALID_CODE')
        code = code.rstrip()+'\n'
        tree = ast.parse(code)
        if key == 'tests' and not any(isinstance(node, (ast.Assert, ast.Call)) and
                (isinstance(node, ast.Assert) or (isinstance(node.func, ast.Attribute) and node.func.attr.startswith('assert')))
                for node in ast.walk(tree)):
            raise ValueError('TEST_ASSERTION_REQUIRED')
        files.append({'path': name, 'text': code, 'sha': hashlib.sha256(code.encode()).hexdigest()})
    return {'id': uuid.uuid4().hex, 'files': files, 'syntax': 'AST_VALID', 'tests_executed': False}


def create_files(draft, ident, root):
    """GUI approval only; fixed names in an exclusive new directory, no overwrite."""
    from native_editor_bridge import checked_path
    if not isinstance(draft, dict) or ident != draft.get('id') or not isinstance(ident, str) or len(ident) != 32 or any(c not in '0123456789abcdef' for c in ident):
        raise ValueError('DRAFT_NOT_FOUND')
    root = Path(root).resolve()
    parent = root/'BRAINNET_GENERATED'
    parent.mkdir(exist_ok=True)
    parent = checked_path('BRAINNET_GENERATED', root)
    target = parent/ident
    target.mkdir(exist_ok=False)
    written = []
    try:
        for row, name in zip(draft['files'], ('solution.py', 'test_solution.py'), strict=True):
            if row['path'] != name or hashlib.sha256(row['text'].encode()).hexdigest() != row['sha']:
                raise ValueError('DRAFT_CHANGED')
            p = target/name
            with p.open('xb') as stream:
                stream.write(row['text'].encode())
            written.append(p)
    except Exception:
        # No destructive rollback: report partial creation and leave evidence.
        raise ValueError('CREATE_INCOMPLETE')
    return {'ok': True, 'status': 'FILES_CREATED', 'paths': [p.relative_to(root).as_posix() for p in written], 'tests_executed': False}
