# =============================================================================
# council/world_model.py — Modelo Mental Genérico (Scene Graph)
# =============================================================================

from dataclasses import dataclass, field
from typing import Optional, List, Dict

@dataclass
class ActionAffordance:
    """O que pode ser feito com um objeto (Ex: CLICK, TYPE, SEND)."""
    name: str
    target_id: str
    payload: Optional[str] = None

@dataclass
class SemanticObject:
    """Qualquer elemento na tela, não importa o aplicativo."""
    id: str
    obj_type: str            # "textbox" | "button" | "message" | "image" | "canvas"
    role: Optional[str]      # "prompt" | "send" | "search" | "login"
    bbox: Optional[dict] = None
    text: str = ""
    affordances: List[ActionAffordance] = field(default_factory=list)

@dataclass
class Panel:
    """Uma divisão da tela (Sidebar, Editor, Console)."""
    name: str
    objects: List[SemanticObject] = field(default_factory=list)

@dataclass
class Window:
    """Uma janela do sistema operacional ou aba do navegador."""
    id: str
    title: str
    panels: Dict[str, Panel] = field(default_factory=dict)

@dataclass
class Scene:
    """O estado completo do ambiente em um dado momento."""
    windows: Dict[str, Window] = field(default_factory=dict)
    active_window_id: Optional[str] = None

    def find_object(self, obj_type: str, role: Optional[str] = None) -> Optional[SemanticObject]:
        """Busca um objeto por tipo e papel no mundo inteiro."""
        for win in self.windows.values():
            for panel in win.panels.values():
                for obj in panel.objects:
                    if obj.obj_type == obj_type:
                        if role is None or obj.role == role:
                            return obj
        return None

    def get_latest_message(self) -> Optional[SemanticObject]:
        """Pega a última mensagem (útil para chats)."""
        latest = None
        for win in self.windows.values():
            for panel in win.panels.values():
                for obj in panel.objects:
                    if obj.obj_type == "message":
                        latest = obj # Assume que a ordem de leitura é cronológica
        return latest