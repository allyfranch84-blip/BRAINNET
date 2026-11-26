"""Category-level UI site profiles (Chat IA, Streaming, IDE, Rede social).

Profiles describe expected concepts and locate strategies. They are not
per-site Playwright locators and they do not authorize action.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


PROFILES_DIR = Path(__file__).resolve().parent / 'knowledge' / 'ui_profiles'


@dataclass(frozen=True)
class ExpectedElement:
    kind: str
    role: str
    required: bool = False


@dataclass(frozen=True)
class UISiteProfile:
    id: str
    category: str
    instances: tuple
    expected_elements: tuple
    workflow: tuple
    possible_actions: tuple
    ocr_tokens: tuple
    process_hints: tuple
    locate_strategies: tuple

    def to_dict(self):
        return {
            'id': self.id,
            'category': self.category,
            'instances': list(self.instances),
            'expected_elements': [{'kind': e.kind, 'role': e.role, 'required': e.required}
                                  for e in self.expected_elements],
            'workflow': list(self.workflow),
            'possible_actions': list(self.possible_actions),
            'ocr_tokens': list(self.ocr_tokens),
            'process_hints': list(self.process_hints),
            'locate_strategies': list(self.locate_strategies),
        }


def _as_tuple(value) -> tuple:
    if not isinstance(value, list):
        raise ValueError('profile list fields must be arrays')
    return tuple(str(item) for item in value)


def load_profile(path: Path) -> UISiteProfile:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('profile must be an object')
    elements = []
    for item in data.get('expected_elements') or []:
        if not isinstance(item, dict) or not item.get('kind') or not item.get('role'):
            raise ValueError('invalid expected_elements')
        elements.append(ExpectedElement(str(item['kind']), str(item['role']), bool(item.get('required'))))
    return UISiteProfile(
        id=str(data['id']),
        category=str(data['category']),
        instances=_as_tuple(data.get('instances') or []),
        expected_elements=tuple(elements),
        workflow=_as_tuple(data.get('workflow') or []),
        possible_actions=_as_tuple(data.get('possible_actions') or []),
        ocr_tokens=tuple(t.casefold() for t in _as_tuple(data.get('ocr_tokens') or [])),
        process_hints=tuple(t.casefold() for t in _as_tuple(data.get('process_hints') or [])),
        locate_strategies=_as_tuple(data.get('locate_strategies') or ['UIA']),
    )


def load_profiles(directory: Path | None = None) -> list[UISiteProfile]:
    folder = Path(directory) if directory is not None else PROFILES_DIR
    profiles = []
    for path in sorted(folder.glob('*.json')):
        if path.name.startswith('_'):
            continue
        profiles.append(load_profile(path))
    return profiles
