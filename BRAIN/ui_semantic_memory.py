"""Optional JSON memory of recognized UI instances.

Writes only to a caller-supplied directory. Never touches Kernel DBs or config.
"""
from __future__ import annotations

from pathlib import Path
import json
import re


def _key(name: str) -> str:
    text = re.sub(r'[^a-z0-9]+', '_', str(name).casefold()).strip('_')
    if not text or len(text) > 64:
        raise ValueError('invalid instance name')
    return text


def remember_instance(directory: Path, *, instance: str, category: str, elements: list, workflow=(), extra=None) -> Path:
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{_key(instance)}.json'
    payload = {
        'instance': instance,
        'category': category,
        'elements': list(elements),
        'workflow': list(workflow),
        'action_authorized': False,
    }
    if extra:
        payload['extra'] = extra
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return path


def recall_instance(directory: Path, instance: str) -> dict | None:
    path = Path(directory) / f'{_key(instance)}.json'
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding='utf-8'))
    return data if isinstance(data, dict) else None
