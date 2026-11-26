"""Attention anchors versus the single Windows physical cursor.

An anchor is a point of attention (window, bbox, object, last seen).
It is not a cursor. Mapping an anchor to the physical cursor does not click.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import time
import uuid


PHYSICAL_CURSOR_ID = '0'


@dataclass
class PhysicalCursor:
    cursor_id: str = PHYSICAL_CURSOR_ID
    moved: bool = False

    def to_dict(self):
        return {
            'cursor_id': self.cursor_id,
            'kind': 'physical',
            'count': 1,
            'moved': self.moved,
            'note': 'Windows exposes a single system cursor.',
        }


@dataclass
class AttentionAnchor:
    anchor_id: str
    hwnd: int | None = None
    pid: int | None = None
    element_id: str | None = None
    tracked_object: str | None = None
    bbox: tuple | None = None
    confidence: float | None = None
    state: dict = field(default_factory=dict)
    last_seen_observation_id: str | None = None
    last_seen_at: float | None = None

    def to_dict(self):
        return {
            'anchor_id': self.anchor_id,
            'kind': 'attention_anchor',
            'hwnd': self.hwnd,
            'pid': self.pid,
            'element_id': self.element_id,
            'tracked_object': self.tracked_object,
            'bbox': list(self.bbox) if self.bbox else None,
            'confidence': self.confidence,
            'state': dict(self.state),
            'last_seen_observation_id': self.last_seen_observation_id,
            'last_seen_at': self.last_seen_at,
            'moves_mouse': False,
            'action_authorized': False,
        }


class AttentionRegistry:
    def __init__(self):
        self.physical = PhysicalCursor()
        self._anchors: dict[str, AttentionAnchor] = {}

    def attach(self, *, hwnd=None, pid=None, element_id=None, tracked_object=None, bbox=None,
               observation_id=None, state=None, confidence=None) -> AttentionAnchor:
        anchor = AttentionAnchor(
            anchor_id=uuid.uuid4().hex[:12],
            hwnd=hwnd, pid=pid, element_id=element_id, tracked_object=tracked_object,
            bbox=tuple(bbox) if bbox else None,
            confidence=confidence,
            state=dict(state or {}),
            last_seen_observation_id=observation_id,
            last_seen_at=time.monotonic(),
        )
        self._anchors[anchor.anchor_id] = anchor
        return anchor

    def get(self, anchor_id: str) -> AttentionAnchor | None:
        return self._anchors.get(anchor_id)

    def all(self) -> list[AttentionAnchor]:
        return list(self._anchors.values())

    def resolve_physical_target(self, anchor_id: str) -> dict:
        """Map attention to a screen bbox. Does not move or click."""
        anchor = self._anchors.get(anchor_id)
        if anchor is None:
            return {'status': 'NOT_FOUND', 'action_authorized': False, 'physical_moved': False}
        if not anchor.bbox:
            return {'status': 'BOUNDS_UNKNOWN', 'attention_anchor': anchor.to_dict(),
                    'action_authorized': False, 'physical_moved': False}
        return {
            'status': 'RESOLVED',
            'attention_anchor': anchor.to_dict(),
            'physical_cursor': self.physical.to_dict(),
            'bbox': list(anchor.bbox),
            'action_authorized': False,
            'physical_moved': False,
            'next_step_if_authorized': 'anchor_then_physical_cursor_then_click_then_return',
        }


# Compatibility aliases for the previous naming.
VirtualCursor = AttentionAnchor
VirtualCursorRegistry = AttentionRegistry
