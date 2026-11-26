"""Compatibility shim: attention anchors used to be called virtual cursors."""
from attention_anchor import (  # noqa: F401
    PHYSICAL_CURSOR_ID,
    AttentionAnchor,
    AttentionRegistry,
    PhysicalCursor,
    VirtualCursor,
    VirtualCursorRegistry,
)
