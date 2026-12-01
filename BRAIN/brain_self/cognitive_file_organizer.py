"""Organização conservadora de arquivos baseada em evidência estrutural.

O inventário nunca lê conteúdo de perfis, bancos ou segredos. Aplicação requer
um plano explícito e opera apenas dentro de uma raiz temporária autorizada.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import time
import uuid
import threading

PROTECTED = {'.git', 'node_modules', '.venv', 'venv', '_worktrees', 'profiles', 'models',
             'BRAINNET', '.sync_logs', '.pytest_cache', '__pycache__', 'dist', 'build',
             'knowledge', 'DATA', 'tools', 'long_drafts'}
PRIVATE_SUFFIXES = {'.db', '.sqlite', '.sqlite3', '.env', '.key', '.pem', '.pfx', '.zim', '.gguf'}


def _inside(root: Path, path: Path) -> bool:
    return path == root or root in path.parents


def _safe(root: Path, relative: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute() or '..' in candidate.parts or not candidate.parts:
        raise ValueError('INVALID_PATH')
    current = root
    for part in candidate.parts:
        current = current / part
        if current.is_symlink() or (current.exists() and os.path.isjunction(current)):
            raise ValueError('REPARSE_POINT')
    result = current.resolve(strict=False)
    if not _inside(root, result):
        raise ValueError('OUTSIDE_ROOT')
    return result


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _category(path: Path) -> tuple[str, str, float]:
    name = path.name.lower()
    if path.suffix.lower() in PRIVATE_SUFFIXES or name.startswith('.env'):
        return 'private_or_persistent', 'extensão protegida', 0.98
    if name.startswith('test_') or name.startswith('teste_'):
        return 'test', 'convenção de teste', 0.9
    if 'report' in name or 'relatorio' in name:
        return 'report', 'função documental no nome', 0.8
    if path.suffix.lower() == '.py':
        return 'python_code', 'estrutura Python', 0.75
    if path.suffix.lower() in {'.md', '.txt'}:
        return 'documentation', 'formato documental', 0.65
    if path.suffix.lower() in {'.json', '.toml', '.yaml', '.yml'}:
        return 'configuration_or_data', 'formato estruturado', 0.6
    if path.suffix.lower() in {'.log', '.tmp', '.pyc'}:
        return 'generated', 'formato transitório', 0.8
    return 'unknown', 'sem evidência suficiente', 0.2


class CognitiveFileOrganizer:
    def __init__(self, root: str | Path, *, exclude: set[str] | None = None, cache_file: str | Path | None = None):
        self.root = Path(root).resolve(strict=True)
        self.cache: dict[str, dict] = {}
        self.exclude = PROTECTED | (exclude or set())
        self.cache_file = Path(cache_file).resolve() if cache_file else None
        if self.cache_file and self.cache_file.is_file():
            try:
                data = json.loads(self.cache_file.read_text(encoding='utf-8'))
                if data.get('root') == str(self.root) and data.get('schema') == 2:
                    self.cache = data.get('entries', {})
            except (OSError, ValueError, AttributeError):
                # A damaged optimization cache must not block a read-only audit.
                self.cache = {}

    def inventory(self, *, deadline_seconds: float | None = None,
                  cancel: threading.Event | None = None, max_hash_bytes: int = 2_000_000) -> dict:
        started = time.perf_counter()
        records = []
        graph = {}
        hashes = {}
        reused = 0
        interrupted = False
        for directory, dirs, files in os.walk(self.root, followlinks=False):
            base = Path(directory)
            dirs[:] = sorted(d for d in dirs if d not in self.exclude and not (base / d).is_symlink() and not os.path.isjunction(base / d))
            for name in sorted(files):
                if (cancel and cancel.is_set()) or (deadline_seconds is not None and time.perf_counter() - started >= deadline_seconds):
                    interrupted = True
                    break
                path = base / name
                rel = path.relative_to(self.root).as_posix()
                if self.cache_file and path in {self.cache_file, self.cache_file.with_name(self.cache_file.name + '.tmp')}:
                    continue
                if path.is_symlink() or any(part in self.exclude for part in path.relative_to(self.root).parts):
                    continue
                try:
                    stat = path.stat()
                except OSError:
                    records.append({'path': rel, 'category': 'unavailable', 'risk': 'high'})
                    continue
                category, evidence, confidence = _category(path)
                fingerprint = (stat.st_size, stat.st_mtime_ns, max_hash_bytes)
                prior = self.cache.get(rel)
                if prior and tuple(prior['fingerprint']) == fingerprint:
                    item = dict(prior['item'])
                    reused += 1
                else:
                    try:
                        digest = None if category == 'private_or_persistent' or stat.st_size > max_hash_bytes else _hash(path)
                    except OSError:
                        records.append({'path': rel, 'category': 'unavailable', 'risk': 'high'})
                        continue
                    imports = []
                    dynamic = False
                    if category in {'python_code', 'test'} and path.suffix.lower() == '.py':
                        try:
                            source = path.read_text(encoding='utf-8')
                            tree = ast.parse(source)
                            imports = sorted({node.module or '' for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)} | {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names})
                            dynamic = any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {'__import__', 'eval', 'exec'} for node in ast.walk(tree))
                        except (UnicodeError, SyntaxError, OSError):
                            dynamic = True
                    item = {'path': rel, 'identity': digest, 'size': stat.st_size, 'category': category,
                            'function': evidence, 'confidence': confidence, 'risk': 'high' if dynamic or category in {'unknown', 'private_or_persistent'} else 'low',
                            'imports': imports, 'dynamic_dependency': dynamic}
                    self.cache[rel] = {'fingerprint': fingerprint, 'item': item}
                records.append(item)
                graph[rel] = item.get('imports', [])
                if item.get('identity'):
                    hashes.setdefault(item['identity'], []).append(rel)
            if interrupted:
                break
        if self.cache_file:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.cache_file.with_name(self.cache_file.name + '.tmp')
            temporary.write_text(json.dumps({'schema': 2, 'root': str(self.root), 'entries': self.cache}), encoding='utf-8')
            temporary.replace(self.cache_file)
        return {'root': str(self.root), 'files': records, 'dependencies': graph,
                'duplicates': [paths for paths in hashes.values() if len(paths) > 1],
                'reused': reused, 'interrupted': interrupted,
                'elapsed_ms': round((time.perf_counter() - started) * 1000, 2), 'llm_calls': 0}

    def plan(self, inventory: dict) -> dict:
        # Propostas apenas de arquivos gerados isolados: código e relatórios podem
        # ter referências textuais, imports e caminhos dinâmicos desconhecidos.
        proposals = []
        if inventory.get('root') != str(self.root) or inventory.get('interrupted', True):
            return {'root': str(self.root), 'mode': 'dry-run', 'proposals': proposals,
                    'status': 'INCOMPLETE_INVENTORY', 'complete': False}
        for item in inventory['files']:
            if item['category'] != 'generated' or item['risk'] != 'low' or not item.get('identity'):
                continue
            source = item['path']
            if '/' in source:
                continue
            target = f'generated/{source}'
            if (self.root / target).exists():
                continue
            proposals.append({'source': source, 'target': target, 'sha256': item['identity'],
                              'reason': 'artefato transitório na raiz', 'dependencies': [],
                              'confidence': item['confidence'], 'risk': 'medium',
                              'validation': 'hash antes e depois', 'rollback': 'retornar ao caminho original'})
        return {'root': str(self.root), 'mode': 'dry-run', 'proposals': proposals,
                'status': 'PROPOSED', 'complete': True}

    def apply(self, plan: dict, journal: str | Path, *, authorized: bool = False) -> dict:
        if not authorized or plan.get('root') != str(self.root):
            raise PermissionError('AUTHORIZATION_REQUIRED')
        if plan.get('complete') is not True:
            raise ValueError('INCOMPLETE_PLAN')
        journal_path = Path(journal).resolve(strict=False)
        if not _inside(self.root, journal_path) or journal_path.exists():
            raise ValueError('INVALID_JOURNAL')
        prepared = []
        for entry in plan['proposals']:
            source, target = _safe(self.root, entry['source']), _safe(self.root, entry['target'])
            if not source.is_file() or target.exists() or _hash(source) != entry['sha256']:
                raise ValueError('SOURCE_CHANGED_OR_COLLISION')
            prepared.append((source, target, entry))
        events = []
        for source, target, entry in prepared:
            target.parent.mkdir(parents=True, exist_ok=True)
            _safe(self.root, entry['target'])
            event = {'id': uuid.uuid4().hex, **entry, 'state': 'prepared'}
            events.append(event)
            journal_path.write_text(json.dumps(events, indent=2), encoding='utf-8')
            source.rename(target)
            event['state'] = 'verified' if _hash(target) == entry['sha256'] else 'inconclusive'
            journal_path.write_text(json.dumps(events, indent=2), encoding='utf-8')
            if event['state'] != 'verified':
                raise RuntimeError('HASH_MISMATCH')
        return {'journal': str(journal_path), 'events': events}

    def rollback(self, journal: str | Path) -> dict:
        path = Path(journal).resolve(strict=True)
        if not _inside(self.root, path):
            raise ValueError('INVALID_JOURNAL')
        events = json.loads(path.read_text(encoding='utf-8'))
        for event in reversed(events):
            source, target = _safe(self.root, event['source']), _safe(self.root, event['target'])
            if event['state'] == 'rolled_back':
                continue
            if source.exists() or not target.is_file() or _hash(target) != event['sha256']:
                raise ValueError('ROLLBACK_CONFLICT')
            target.rename(source)
            event['state'] = 'rolled_back'
            path.write_text(json.dumps(events, indent=2), encoding='utf-8')
        return {'events': events}
