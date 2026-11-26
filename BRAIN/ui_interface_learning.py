"""Incremental interface learning: provisional category profiles, not a second brain.

Writes only to a caller-supplied directory. Never authorizes action.
Match support is a normalized weight, not a calibrated probability.
"""
from __future__ import annotations

from pathlib import Path
import json
import re
import time


def _slug(value: str) -> str:
    text = re.sub(r'[^a-z0-9]+', '_', str(value).casefold()).strip('_')
    if not text or len(text) > 64:
        raise ValueError('invalid profile key')
    return text


def _kinds_from_world(world: dict) -> list[dict]:
    seen = []
    for item in world.get('important_elements') or []:
        kind = item.get('kind')
        if kind and kind not in {row['kind'] for row in seen}:
            seen.append({'kind': kind, 'role': item.get('role') or kind.casefold(),
                         'required': kind in ('Textbox', 'Button', 'Document', 'Tree', 'List')})
    return seen


def _fingerprint(world: dict) -> str:
    kinds = sorted((world.get('kinds') or {}).keys())
    return _slug((world.get('category') or 'unknown') + '_' + '_'.join(kinds[:6] or ['empty']))


def load_learned(directory: Path) -> list[dict]:
    folder = Path(directory)
    if not folder.is_dir():
        return []
    rows = []
    for path in sorted(folder.glob('provisional_*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(data, dict):
            data['_path'] = str(path)
            rows.append(data)
    return rows


def learn_from_world(world: dict, directory: Path, *, min_support=0.5) -> dict:
    """Create or refine a provisional profile when the instance is unknown.

    Known instances are skipped. Does not write Kernel DBs.
    """
    if world.get('status') != 'OBSERVED' or not world.get('category'):
        return {'status': 'SKIPPED', 'reason': 'no_category', 'action_authorized': False}
    support = world.get('support')
    if support is not None and support < min_support:
        return {'status': 'SKIPPED', 'reason': 'low_support', 'support': support, 'action_authorized': False}
    if world.get('instance') not in (None, 'UNKNOWN') and not world.get('generalized'):
        return {'status': 'KNOWN', 'instance': world.get('instance'), 'category': world.get('category'),
                'action_authorized': False}
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    key = _fingerprint(world)
    path = folder / f'provisional_{key}.json'
    now = time.time()
    elements = _kinds_from_world(world)
    if path.is_file():
        prior = json.loads(path.read_text(encoding='utf-8'))
        observations = int(prior.get('observations') or 1) + 1
        merged = {item['kind']: item for item in (prior.get('expected_elements') or [])}
        for item in elements:
            merged.setdefault(item['kind'], item)
        payload = {
            **prior,
            'status': 'PROVISIONAL',
            'expected_elements': list(merged.values()),
            'observations': observations,
            'last_match_score': world.get('match_score'),
            'last_support': support,
            'updated_at': now,
            'action_authorized': False,
        }
        payload.pop('_path', None)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        return {'status': 'REFINED', 'path': str(path), 'observations': observations,
                'category': world.get('category'), 'action_authorized': False}
    payload = {
        'id': f'provisional_{key}',
        'status': 'PROVISIONAL',
        'category': world['category'],
        'instances': [],
        'expected_elements': elements,
        'workflow': list(world.get('workflow') or []),
        'possible_actions': list(world.get('possible_actions') or []),
        'observations': 1,
        'match_score': world.get('match_score'),
        'support': support,
        'probability': None,
        'created_at': now,
        'action_authorized': False,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'status': 'CREATED', 'path': str(path), 'category': world.get('category'),
            'observations': 1, 'action_authorized': False}
