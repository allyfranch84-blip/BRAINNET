"""P61.1B — explicit fictional teaching in the real chat, no model or actions.

Session-only, one active workspace, no persistence or real-world fact claims.
The grammar is deliberately small; unsupported input abstains without fallback.
"""
import re
import unicodedata
from threading import RLock
from uuid import uuid4
from abstract_understanding import (
    AbstractUnderstanding, Observation, Proposal, Relation, PremiseReceipt,
    PREDICATES, MAX_RELATIONS,
)

SCOPE = "lab:chat"
NAME = r"[^\W\d_]{1,32}"
NP = rf"(?:(?:o|a|um|uma)\s+)?{NAME}"
VERBS = {v: k for k, v in PREDICATES.items()}
VERB = "|".join(re.escape(v) for v in sorted(VERBS, key=len, reverse=True))
TEACH = re.compile(rf"^aprenda que\s+({NP})\s+(?:(não)\s+)?({VERB})\s+({NP})[.!]?$", re.I)
DESCRIBE = re.compile(rf"^(?:descreva|explique|o que (?:você )?sabe sobre)\s+({NP})[?.!]?$", re.I)
PARTS = re.compile(rf"^(?:quais componentes|o que)\s+({NP})\s+possui[?.!]?$", re.I)
HELP = ("Use nomes fictícios de uma palavra. Ex.: Aprenda que o Nexor possui um Tavor. "
        "Confirme com o código apresentado. Depois: Descreva o Nexor; "
        "Quais componentes o Nexor possui? /cognicao sair encerra o modo; "
        "/cognicao iniciar reabre na conversa atual. Premissas em RAM, não fatos verificados.")

def identity(surface):
    value = unicodedata.normalize("NFC", surface.strip())
    return re.sub(r"^(?:o|a|um|uma)\s+", "", value, flags=re.I).casefold()

def reply(status, message):
    return {"status": status, "reply": message, "logs": [], "dispatched": False,
            "cognition_lab": True, "goal_verified": False}

class CognitiveChatLab:
    def __init__(self):
        self._lock = RLock()
        self._enabled = False
        self._chat = None
        self._pending = None
        self._pending_chat = None
        self._lexicon = {}
        self._brain = AbstractUnderstanding(self._resolve, lambda _: None)

    def _resolve(self, ident):
        return [{"id": ident, "surface": self._lexicon[ident]}] if ident in self._lexicon else []

    @staticmethod
    def _explicit(text):
        return re.match(r"^/cogni(?:ção|cao)(?:\s|$)", text, re.I) is not None

    @staticmethod
    def _natural(text):
        text = unicodedata.normalize("NFC", text.strip())
        m = re.fullmatch(r"aprenda como premissa fictícia que\s+(.+)", text, re.I)
        if m:
            return "aprenda que "+m.group(1)
        m = re.fullmatch(r"no laboratório,\s*(.+)", text, re.I)
        if m:
            return m.group(1)
        return None

    def handles(self, text, chat):
        with self._lock:
            return (self._explicit(text) or self._natural(text) is not None
                    or (self._pending is not None and self._pending_chat == chat
                        and re.fullmatch(r"confirmo\s+[0-9a-f]{12}[.!]?", text, re.I) is not None)
                    or (self._enabled and self._chat == chat and not text.startswith('/')))

    def handle(self, text, chat):
        with self._lock:
            text = unicodedata.normalize("NFC", text.strip())
            if len(text) > 500:
                return reply("LAB_UNSUPPORTED", "Entrada acima do limite experimental. "+HELP)
            if self._explicit(text):
                command = re.sub(r"^/cogni(?:ção|cao)\s*", "", text, flags=re.I).casefold()
                if command == "iniciar":
                    self._enabled = True
                    self._chat = chat
                    self._pending = None
                    return reply("LAB_ACTIVE", "Modo de aprendizagem fictícia ativo nesta conversa. "+HELP)
                if command == "sair":
                    self._enabled = False
                    self._pending = None
                    return reply("LAB_INACTIVE", "Chat normal restaurado. Premissas permanecem em RAM até encerrar o processo.")
                if command == "status":
                    return reply("LAB_STATUS", ("Ativo nesta conversa. " if self._enabled and self._chat == chat else "Inativo nesta conversa. ")+HELP)
                return reply("LAB_UNSUPPORTED", HELP)
            natural = self._natural(text)
            if natural is not None:
                text = natural
            pending_here = self._pending is not None and self._pending_chat == chat
            confirming = re.fullmatch(r"confirmo\s+[0-9a-f]{12}[.!]?", text, re.I)
            if natural is None and not (self._enabled and self._chat == chat) and not (pending_here and confirming):
                return reply("LAB_INACTIVE", "Ative /cognicao iniciar ou declare uma premissa fictícia.")
            confirmation = re.fullmatch(r"confirmo\s+([0-9a-f]{12})[.!]?", text, re.I)
            if confirmation:
                pending = self._pending
                if pending is None or self._pending_chat != chat or pending[0] != confirmation.group(1).lower():
                    return reply("LAB_CONFIRMATION_REQUIRED", "Código incorreto ou proposta ausente. "+HELP)
                self._pending = None
                code, proposal, surfaces = pending
                # Bounded lexicon; no external identity or private data storage.
                additions = set(surfaces) - self._lexicon.keys()
                if len(self._lexicon) + len(additions) > 2*MAX_RELATIONS:
                    return reply("LAB_CAPACITY_LIMIT", "Limite da memória experimental atingido.")
                for ident, surface in surfaces.items():
                    self._lexicon.setdefault(ident, surface)
                status = self._brain.assume(proposal, PremiseReceipt(
                    proposal.relation.fingerprint, Observation("text", "confirm-"+code)))
                messages = {
                    "ASSUMED_IN_SCOPE": "Premissa fictícia registrada como relação, não como resposta pronta.",
                    "ALREADY_ASSUMED": "Essa relação já está registrada.",
                    "CONFLICT": "Premissas contraditórias; não vou apresentar essa relação como conhecimento consistente.",
                    "CAPACITY_LIMIT": "Limite de relações atingido.",
                }
                return reply("LAB_"+status, messages.get(status, "Premissa não registrada."))
            match = TEACH.fullmatch(text)
            if match:
                s, negative, verb, o = match.groups()
                sid, oid = identity(s), identity(o)
                code = uuid4().hex[:12]
                proposal = Proposal(Relation(sid, VERBS[verb.casefold()], oid, SCOPE, bool(negative)),
                                    Observation("text", "proposal-"+code))
                self._pending = (code, proposal, {sid:s, oid:o})
                self._pending_chat = chat
                return reply("LAB_CONFIRMATION_REQUIRED", "Premissa proposta: "+s+" "+("não " if negative else "")+verb+" "+o+".\nPara registrar como ficção, envie: confirmo "+code)
            self._pending = None
            match = DESCRIBE.fullmatch(text) or PARTS.fullmatch(text)
            if match:
                predicate = "has_part" if PARTS.fullmatch(text) else None
                result = self._brain.write(identity(match.group(1)), SCOPE, predicate)
                if result["status"] == "UNKNOWN":
                    return reply("LAB_UNKNOWN", "Ainda não tenho relações ensinadas para essa consulta.")
                if result["status"] == "CONFLICT":
                    return reply("LAB_CONFLICT", "Existem premissas contraditórias; não posso compor uma resposta consistente.")
                return reply("LAB_ASSUMED_IN_SCOPE", result["text"]+"\n\nOrigem: premissas fictícias confirmadas pelo usuário, não fatos verificados.")
            return reply("LAB_UNSUPPORTED", "Não compreendi essa estrutura no laboratório. Não consultei um modelo. "+HELP)
