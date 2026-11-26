# =============================================================================
# council/cursor_manager.py — Gerenciador de Múltiplos Cursores
# =============================================================================

import logging
from typing import Dict, Optional
from .world_model import SemanticObject, Scene

logger = logging.getLogger("Council.Cursors")

class VirtualCursor:
    def __init__(self, cursor_id: str, target_window: str):
        self.cursor_id = cursor_id
        self.target_window = target_window
        self.focused_object: Optional[SemanticObject] = None

class CursorManager:
    """
    Permite que a Brainnet tenha "múltiplas mãos".
    Um cursor pode estar no VS Code, outro no ChatGPT, sem interferência.
    """
    def __init__(self):
        self.cursors: Dict[str, VirtualCursor] = {}

    def create_cursor(self, cursor_id: str, target_window: str) -> VirtualCursor:
        cursor = VirtualCursor(cursor_id, target_window)
        self.cursors[cursor_id] = cursor
        logger.info(f"Cursor Virtual '{cursor_id}' criado para a janela '{target_window}'")
        return cursor

    def focus_object(self, cursor_id: str, obj: SemanticObject) -> None:
        if cursor_id in self.cursors:
            self.cursors[cursor_id].focused_object = obj
            logger.info(f"Cursor '{cursor_id}' focado no objeto '{obj.id}' ({obj.obj_type})")