# =============================================================================
# council/bcp_protocol.py — Brain Cognitive Protocol (BCP) v1.0
# =============================================================================

from __future__ import annotations
import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Optional, List

# =============================================================================
# 1. O ENVELOPE (A base de tudo)
# =============================================================================

@dataclass
class BCPEnvelope:
    """
    O contêiner universal. Qualquer mensagem na Brainnet usa este envelope.
    Ele permite roteamento, versionamento e rastreabilidade.
    """
    protocol_version: str = "1.0"
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str = ""
    mission_id: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    origin_node: str = ""        # Ex: "browser_extension_1", "android_phone", "kernel"
    destination_node: str = ""   # Ex: "brainnet_kernel"

    type: str = ""               # "OBSERVATION", "MISSION_START", "ACTION_REQUEST", "STATUS", "QUESTION", "PATCH_READY"
    payload: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_json(cls, json_str: str) -> "BCPEnvelope":
        data = json.loads(json_str)
        return cls(**data)

# =============================================================================
# 2. PAYLOADS ESPECÍFICOS (Factos, Eventos, Ações)
# =============================================================================

@dataclass
class ObservationPayload:
    """O sensor envia FATOS, nunca interpretações."""
    environment: str             # "web", "windows_desktop", "android_ui"
    facts: dict[str, Any]        # Ex: {"url": "...", "title": "...", "objects": [...]}
    events: list[str]            # Ex: ["user_pressed_enter", "scroll_down"]
    artifacts: list[str] = field(default_factory=list) # Ex: ["screenshot_001.png"]

@dataclass
class ActionRequestPayload:
    """O Cérebro (ou outro nó) pede uma ação."""
    action_type: str             # "modify_file", "click", "type", "open_url"
    target: str                  # Caminho do arquivo, seletor, etc.
    parameters: dict[str, Any]
    evidence_refs: list[str] = field(default_factory=list)

@dataclass
class StatusPayload:
    """Atualizações assíncronas de uma missão longa."""
    status: str                  # "working", "waiting_for_input", "error"
    current_step: str
    thought: Optional[str] = None

@dataclass
class QuestionPayload:
    """A Brainnet precisa de uma decisão humana ou de outro nó."""
    question: str
    options: list[str] = field(default_factory=list)

@dataclass
class PatchReadyPayload:
    """A Brainnet terminou um trabalho e está pronta para aplicar."""
    diff: str
    description: str
    evidence: list[str] = field(default_factory=list)

# =============================================================================
# 3. FÁBRICAS DE MENSAGENS (Utilitários)
# =============================================================================

def create_envelope(msg_type: str, payload: Any, origin: str, mission_id: str = "", session_id: str = "") -> BCPEnvelope:
    return BCPEnvelope(
        type=msg_type,
        origin_node=origin,
        destination_node="brainnet_kernel",
        mission_id=mission_id,
        session_id=session_id,
        payload=asdict(payload) if payload else {}
    )