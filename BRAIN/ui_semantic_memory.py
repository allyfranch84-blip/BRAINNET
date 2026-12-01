"""Optional JSON memory of recognized UI instances.

Writes only to a caller-supplied directory. Never touches Kernel DBs or config.
"""
from __future__ import annotations

from pathlib import Path
from collections import OrderedDict
import json
import math
import re
import threading
import time

from ui_ontology import UIKind, catalog_affordances, kind_from_role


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


class SpatialConceptMemory:
    """Bounded session memory of registered UI observations, never action targets.

    Stores normalized geometry and ontology kinds, not labels, screenshots,
    OCR strings, credentials or inferred permissions. A remembered kind is a
    hypothesis for directing the next observation, not a proven capability.
    """

    def __init__(self, *, capacity=128, ttl=120.0, clock=time.monotonic):
        if type(capacity) is not int or capacity < 1:
            raise ValueError('invalid capacity')
        if not math.isfinite(ttl) or ttl <= 0:
            raise ValueError('invalid ttl')
        self.capacity = capacity
        self.ttl = float(ttl)
        self.clock = clock
        self._entries = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def _identity(app):
        hwnd, pid, started = (app.get(k) for k in ('hwnd', 'pid', 'process_started'))
        if (type(hwnd) is not int or hwnd <= 0 or type(pid) is not int or pid <= 0
                or type(started) not in (int, float) or not math.isfinite(started) or started <= 0):
            return None
        return hwnd, pid, started

    @staticmethod
    def _rect(value):
        if not isinstance(value, (tuple, list)) or len(value) != 4:
            return None
        if any(type(x) not in (int, float) or not math.isfinite(x) for x in value):
            return None
        a, b, c, d = value
        return (a, b, c, d) if a < c and b < d else None

    def _prune(self, now):
        for key, entry in list(self._entries.items()):
            if now - entry['seen_at'] >= self.ttl:
                del self._entries[key]

    def remember_scene(self, scene):
        """Consume a scene with registered physical bounds and process identity."""
        identity = self._identity(scene.app)
        frame = scene.frame
        rect = self._rect(frame.get('window_rect'))
        if not identity or not rect or frame.get('coordinate_space') != 'screen_physical' or not frame.get('registration_id'):
            return 0
        left, top, right, bottom = rect
        width, height = right-left, bottom-top
        count = 0
        with self._lock:
            now = self.clock()
            self._prune(now)
            if not 0 <= now-scene.observed_at < self.ttl:
                return 0
            for element in scene.elements:
                kind = kind_from_role(element.role)
                bbox = self._rect(element.bbox)
                if kind in (UIKind.UNKNOWN, UIKind.WINDOW) or not bbox:
                    continue
                # The primary bounding box itself must come from physical evidence.
                if not element.evidence or element.evidence[0].coordinate_space != 'screen_physical':
                    continue
                if any(e.state.get('offscreen') is True for e in element.evidence):
                    continue
                x1, y1, x2, y2 = bbox
                if not (left <= x1 < x2 <= right and top <= y1 < y2 <= bottom):
                    continue
                relative = ((x1-left)/width, (y1-top)/height, (x2-left)/width, (y2-top)/height)
                key = (identity, kind.value, relative)
                old = self._entries.get(key)
                if old and old['seen_at'] >= scene.observed_at:
                    continue
                self._entries[key] = {
                    'seen_at': scene.observed_at,
                    'sources': tuple(sorted({e.source for e in element.evidence
                                             if e.coordinate_space == 'screen_physical'})),
                    'observations': old['observations']+1 if old else 1,
                }
                self._entries.move_to_end(key)
                while len(self._entries) > self.capacity:
                    self._entries.popitem(last=False)
                count += 1
        return count

    def recall(self, *, app, kind, window_rect):
        """Propose search regions relative to current window geometry, not clicks."""
        identity = self._identity(app)
        rect = self._rect(window_rect)
        if not identity or not rect:
            return []
        kind = UIKind(kind)
        left, top, right, bottom = rect
        width, height = right-left, bottom-top
        hints = []
        with self._lock:
            now = self.clock()
            self._prune(now)
            for (scope, name, rel), entry in reversed(self._entries.items()):
                if scope != identity or name != kind.value:
                    continue
                x1, y1, x2, y2 = rel
                roi = (math.floor(left+x1*width), math.floor(top+y1*height),
                       math.ceil(left+x2*width), math.ceil(top+y2*height))
                hints.append({
                    'kind': name, 'relative_bbox': rel, 'search_roi': roi,
                    'catalog_affordances': [a.value for a in catalog_affordances(kind)],
                    'sources': entry['sources'], 'observations': entry['observations'],
                    'age_seconds': now-entry['seen_at'], 'status': 'REMEMBERED',
                    'requires_revalidation': True, 'action_authorized': False,
                })
        return hints
