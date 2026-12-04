"""P61.1D — user statements acquired without a confirmation turn.

Bounded RAM only; factual verification, passive general extraction and durable
memory remain separate work. No inference, network or action dispatch.
"""
import re
import time
import unicodedata
from threading import RLock
from uuid import uuid4
from abstract_understanding import (
    AbstractUnderstanding, Observation, Proposal, Relation,
    PREDICATES, MAX_RELATIONS, DAY,
)

SCOPE = "lab:chat"
DECLARED = "declared:chat"
NAME = r"[^\W\d_]{1,32}"
NP = rf"(?:(?:o|a|um|uma)\s+)?{NAME}"
VERBS = {v: k for k, v in PREDICATES.items()}
VERB = "|".join(re.escape(v) for v in sorted(VERBS, key=len, reverse=True))
TEACH = re.compile(rf"^aprenda que\s+({NP})\s+(?:(não)\s+)?({VERB})\s+({NP})[.!]?$", re.I)
DESCRIBE = re.compile(rf"^(?:descreva|explique|o que (?:você )?sabe sobre)\s+({NP})[?.!]?$", re.I)
PARTS = re.compile(rf"^(?:quais componentes|o que)\s+({NP})\s+possui[?.!]?$", re.I)
RECALL = re.compile(rf"^o que (?:eu )?te ensinei sobre\s+({NP})[?.!]?$", re.I)
HELP = ("Ex.: Aprenda como premissa fictícia que o Nexor possui um Tavor. "
        "Depois: Descreva o Nexor. Aprenda que X possui Y, fora do laboratório, "
        "registra uma declaração não verificada; consulte com O que te ensinei sobre X? "
        "A gramática é restrita a nomes de uma palavra. Memória temporária em RAM.")

def identity(surface):
    value = unicodedata.normalize("NFC", surface.strip())
    return re.sub(r"^(?:o|a|um|uma)\s+", "", value, flags=re.I).casefold()

def reply(status, message):
    return {"status": status, "reply": message, "logs": [], "dispatched": False,
            "cognition_lab": True, "goal_verified": False}

class CognitiveChatLab:
    def __init__(self, *, clock=time.monotonic):
        self._lock = RLock()
        self._enabled = False
        self._chat = None
        self._fiction_chat = None
        self._fiction_subject = None
        self._lexicon = {}
        self._brain = AbstractUnderstanding(self._resolve, lambda _: None, clock=clock)

    def _resolve(self, ident):
        return [{"id": ident, "surface": self._lexicon[ident]}] if ident in self._lexicon else []

    @staticmethod
    def _explicit(text):
        return re.match(r"^/cogni(?:ção|cao)(?:\s|$)", text, re.I) is not None

    def _route(self, text, chat):
        text = unicodedata.normalize("NFC", text.strip())
        if self._explicit(text):
            return SCOPE, text
        if text.startswith("/"):
            return None
        if re.fullmatch(r"simule o esquecimento de uma memória[.!]?", text, re.I):
            return SCOPE, "/cognicao demonstrar"
        m = re.fullmatch(r"aprenda como premissa fictícia que\s+(.+)", text, re.I)
        if m:
            return SCOPE, "aprenda que "+m.group(1)
        m = re.fullmatch(r"no laboratório,\s*(.+)", text, re.I)
        if m:
            return SCOPE, m.group(1)
        if self._enabled and self._chat == chat:
            return SCOPE, text
        if re.match(r"^aprenda que\s+", text, re.I):
            return DECLARED, text
        if RECALL.fullmatch(text):
            return DECLARED, text
        # In the current fictional conversation, ordinary statements about
        # the explicitly taught subject are also acquired as premises.
        m = TEACH.fullmatch("aprenda que "+text)
        if (m and self._fiction_chat == chat and identity(m.group(1)) == self._fiction_subject
                and self._brain.has_topic(self._fiction_subject, SCOPE)):
            return SCOPE, "aprenda que "+text
        m = DESCRIBE.fullmatch(text) or PARTS.fullmatch(text)
        if m and self._brain.has_topic(identity(m.group(1)), SCOPE):
            return SCOPE, text
        return None

    def handles(self, text, chat):
        with self._lock:
            return self._route(text, chat) is not None

    def handle(self, text, chat):
        with self._lock:
            route = self._route(text, chat)
            if route is None:
                return reply("LAB_INACTIVE", HELP)
            scope, text = route
            if len(text) > 500:
                return reply("LAB_UNSUPPORTED", "Entrada acima do limite experimental. "+HELP)
            if self._explicit(text):
                command = re.sub(r"^/cogni(?:ção|cao)\s*", "", text, flags=re.I).casefold()
                if command == "iniciar":
                    self._enabled = True
                    self._chat = chat
                    return reply("LAB_ACTIVE", "Modo de aprendizagem fictícia ativo nesta conversa. "+HELP)
                if command == "sair":
                    self._enabled = False
                    self._fiction_subject = None
                    self._fiction_chat = None
                    return reply("LAB_INACTIVE", "Modo encerrado. Memórias temporárias permanecem disponíveis.")
                if command == "status":
                    stats = self._brain.retention_status()
                    return reply("LAB_STATUS", ("Ativo nesta conversa. " if self._enabled and self._chat == chat else "Inativo nesta conversa. ")+f"Relações detalhadas: {stats['detailed']}; lembranças vagas: {stats['vague']}; conflitos: {stats['conflicts']}. "+HELP)
                if command == "demonstrar":
                    return self._demonstrate()
                return reply("LAB_UNSUPPORTED", HELP)
            match = TEACH.fullmatch(text)
            if match:
                s, negative, verb, o = match.groups()
                sid, oid = identity(s), identity(o)
                surfaces = {sid:s, oid:o}
                retained = self._brain.retained_identities()
                self._lexicon = {k:v for k,v in self._lexicon.items() if k in retained}
                if len(self._lexicon) + len(set(surfaces) - self._lexicon.keys()) > 3*MAX_RELATIONS:
                    return reply("LAB_CAPACITY_LIMIT", "Limite do léxico experimental atingido.")
                for ident, surface in surfaces.items():
                    self._lexicon.setdefault(ident, surface)
                proposal = Proposal(Relation(sid, VERBS[verb.casefold()], oid, scope, bool(negative)),
                                    Observation("text", "declared-"+uuid4().hex))
                status = self._brain.observe_declaration(proposal)
                if scope == SCOPE and status in ("ASSUMED_IN_SCOPE","ALREADY_ASSUMED","CONFLICT"):
                    self._fiction_chat, self._fiction_subject = chat, sid
                messages = {
                    "ASSUMED_IN_SCOPE": "Aprendi essa relação como premissa fictícia.",
                    "DECLARED_IN_SCOPE": "Registrei o que você me ensinou como informação declarada, ainda não verificada.",
                    "ALREADY_ASSUMED": "Essa relação já estava na memória; reforcei sua retenção.",
                    "ALREADY_DECLARED": "Essa declaração já estava na memória; reforcei a retenção, não a certeza factual.",
                    "CONFLICT": "Registrei uma relação contraditória; não vou tratá-la como conhecimento consistente.",
                    "CAPACITY_LIMIT": "Limite de relações atingido.",
                }
                result=reply("LAB_"+status, messages.get(status, "Relação não registrada."))
                result["learning_acquired"]=status in ("ASSUMED_IN_SCOPE","DECLARED_IN_SCOPE","ALREADY_ASSUMED","ALREADY_DECLARED")
                return result
            match = DESCRIBE.fullmatch(text) or PARTS.fullmatch(text) or RECALL.fullmatch(text)
            if match:
                predicate = "has_part" if PARTS.fullmatch(text) else None
                result = self._brain.write(identity(match.group(1)), scope, predicate)
                if result["status"] == "VAGUE":
                    return reply("LAB_VAGUE", "Tenho uma lembrança vaga de relações ensinadas sobre esse conceito, mas não retenho os detalhes.")
                if result["status"] == "UNKNOWN":
                    return reply("LAB_UNKNOWN", "Ainda não tenho relações ensinadas para essa consulta.")
                if result["status"] == "CONFLICT":
                    return reply("LAB_CONFLICT", "Existem relações contraditórias; não posso compor uma resposta consistente.")
                suffix = "\n\nHá também relações antigas cujos detalhes não retenho; a descrição pode estar incompleta." if result.get("vague") else ""
                origin = "Premissas fictícias declaradas pelo usuário, não fatos verificados." if scope == SCOPE else "Informação declarada pelo usuário, ainda não verificada."
                return reply("LAB_"+result["status"], result["text"]+suffix+"\n\nOrigem: "+origin)
            return reply("LAB_UNSUPPORTED", "Não compreendi essa estrutura de aprendizagem. Não consultei um modelo. "+HELP)

    @staticmethod
    def _demonstrate():
        """Isolated virtual clock, not a mutation of the actual chat memory."""
        now = [0]
        lab = CognitiveChatLab(clock=lambda: now[0])
        lab.handle("Aprenda como premissa fictícia que o Exemplo possui um Componente.", "demo")
        first = lab.handle("/cognicao status", "demo")["reply"]
        now[0] = 16*DAY
        vague = lab.handle("No laboratório, descreva o Exemplo.", "demo")["reply"]
        now[0] = 46*DAY
        expired = lab.handle("No laboratório, descreva o Exemplo.", "demo")["reply"]
        return reply("LAB_SIMULATED", "Simulação isolada com relógio virtual; não altera sua memória real.\n\n"
                     "Dia 0: relação detalhada adquirida.\n\nDia 16: "+vague+"\n\nDia 46: "+expired)
