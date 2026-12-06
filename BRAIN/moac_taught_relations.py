"""Experimental teacher-to-H-MEM-to-procedural writing, without inference.

Relations and exact evidence are teacher proposals, not independently verified
facts. This laboratory never reads or writes an operational memory database.
"""
import json
import os
import re
import sqlite3
import time
from collections import deque
from pathlib import Path

from moac_conceptual_memory import ConceptualIndex
from moac_semantic import canonical
from moac_vehicle import parse_plan, realize, verify_realization, measure, PlanError

SCOPE = "teacher_writing_lab"
PREFIX = "teacher-writing:"
MAX_RELATIONS = 32
MAX_CONCEPTS = 4
MAX_CLAIMS = 24
FIELDS = {"subject", "subject_surface", "number", "predicate", "object_surface",
          "link", "evidence"}
HEADINGS = {"is_a": "Identidade", "has_part": "Estrutura", "part_of": "Estrutura",
            "has_function": "Função", "enables": "Mecanismo", "causes": "Mecanismo",
            "uses": "Mecanismo", "depends_on": "Condições", "occurs_in": "Contexto",
            "contributes_to": "Mecanismo"}

INTERFACE_LESSON = (
    ("interface gráfica", "has_part", "janela", "Uma interface gráfica contém janelas. A relação é uma proposta ensinada."),
    ("interface gráfica", "has_part", "controle", "Uma interface gráfica contém controles. A relação é uma proposta ensinada."),
    ("controle", "has_function", "receber uma ação", "Um controle pode receber uma ação. A função é uma proposta ensinada."),
    ("ver", "has_function", "observar o estado visível", "Ver uma interface coleta observações do estado visível sem alterar a interface."),
    ("abrir", "causes", "item ficar disponível", "Abrir uma janela tenta torná-la disponível. A conclusão exige observação."),
    ("fechar", "causes", "item deixar de estar disponível", "Fechar tenta encerrar uma janela ou dispensar uma superfície."),
    ("passar sobre", "enables", "um destaque temporário", "Passar o ponteiro sobre um controle pode mostrar um destaque ou uma dica sem ativá-lo."),
    ("clicar", "causes", "ativação solicitada", "Clicar solicita a ativação de um controle identificado."),
    ("pressionar", "causes", "entrada solicitada", "Pressionar envia uma entrada de tecla ao alvo identificado."),
    ("copiar", "causes", "a transferência da seleção para a área de transferência", "Copiar envia o conteúdo selecionado à área de transferência."),
    ("mandar", "causes", "mensagem ser submetida", "Mandar ou enviar submete uma mensagem ao destino selecionado."),
    ("subir", "enables", "o aumento de posição ou valor", "Subir pode mudar posição, rolagem ou valor conforme o contexto observado."),
    ("descer", "enables", "a redução de posição ou valor", "Descer pode mudar posição, rolagem ou valor conforme o contexto observado."),
    ("ação", "depends_on", "alvo identificado", "Uma ação requer alvo identificado; a observação deve confirmar alvo e contexto."),
    ("ação", "depends_on", "permissão compatível", "Uma ação requer permissão compatível com seu efeito."),
    ("ação", "depends_on", "verificação posterior", "Uma tentativa de ação só tem resultado verificado após observar seu efeito."),
)

GENERAL_LESSON = (
    ("código", "is_a", "uma representação de instruções e dados", "Código representa instruções e dados segundo as regras de uma linguagem."),
    ("função", "is_a", "uma unidade reutilizável de código", "Uma função agrupa um comportamento que pode receber entradas e produzir um resultado."),
    ("if", "enables", "a seleção de um ramo conforme uma condição", "If seleciona um ramo com base na avaliação da condição."),
    ("else", "enables", "um ramo alternativo quando a condição é falsa", "Else pode definir o ramo alternativo de uma estrutura condicional."),
    ("loop", "enables", "a repetição de um bloco", "Um loop repete um bloco segundo uma regra de iteração."),
    ("while", "enables", "a repetição enquanto uma condição é verdadeira", "While testa a condição antes de cada iteração e pode executar zero vezes."),
    ("porta", "is_a", "uma abertura controlável no sentido físico", "Porta física permite ou impede passagem."),
    ("porta de rede", "is_a", "um identificador lógico de transporte", "Uma porta de rede ajuda a distinguir serviços ou pontos de comunicação no mesmo endereço."),
    ("conversa", "is_a", "uma troca de mensagens entre participantes", "Uma conversa organiza mensagens com sequência e contexto."),
    ("chat", "enables", "uma conversa", "Uma interface de chat oferece meios para compor e trocar mensagens."),
    ("comunicação", "depends_on", "um canal entre os participantes", "Comunicação envolve transmissão de informação. Submissão e recebimento são estados distintos."),
    ("abstração", "has_function", "preservar aspectos relevantes para uma finalidade", "Uma abstração seleciona aspectos de interesse e deixa outros detalhes de fora."),
    ("conceito", "is_a", "uma representação geral de uma categoria ou relação", "Conceitos permitem representar aspectos compartilhados por instâncias diferentes."),
    ("ideia", "is_a", "uma representação mental de uma possibilidade", "Uma ideia pode orientar uma proposta, hipótese ou criação."),
    ("ideal", "is_a", "um padrão ou objetivo desejado", "Um ideal serve de referência para avaliar escolhas ou resultados."),
    ("conexão", "is_a", "um vínculo entre entidades", "Uma conexão pode ser física, lógica ou comunicativa conforme o contexto."),
)

def teach_general_interface(index):
    """Reusable, teacher-attributed general interface lesson with explicit limits."""
    relations = [
        dict(subject=s, subject_surface=s, number="singular", predicate=p,
             object_surface=o, link=o if o == "controle" else None, evidence=e)
        for s, p, o, e in INTERFACE_LESSON + GENERAL_LESSON
    ]
    return teach(index, "interface-actions-v1", relations)


def lab_index(path, *, create=False, read_only=False):
    path = Path(path).resolve()
    if path.name != "hmem_test.db" or path.parent.name != "teacher-writing":
        raise ValueError("TEACHER_LAB_PATH_REQUIRED")
    if not create and not path.is_file():
        raise ValueError("TEACHER_LAB_NOT_FOUND")
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    return ConceptualIndex(path, read_only=read_only)


def _claim(roles):
    return {"subject": roles["subject_surface"], "number": roles["number"],
            "predicate": roles["predicate"], "object": roles["object_surface"],
            "connector": "none"}


def _concept(value):
    if not isinstance(value, str):
        raise ValueError("INVALID_CONCEPT")
    value = canonical(value)
    if not re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+){0,7}", value) or len(value) > 90:
        raise ValueError("INVALID_CONCEPT")
    return value


def teach(index, lesson_id, relations):
    """One transactional, idempotent, explicitly attributed lesson."""
    if not isinstance(lesson_id, str) or not re.fullmatch(r"[a-z0-9_-]{1,64}", lesson_id):
        raise ValueError("INVALID_LESSON")
    if not isinstance(relations, list) or not 1 <= len(relations) <= MAX_RELATIONS:
        raise ValueError("INVALID_RELATION_COUNT")
    proposals, parts, offset = [], [], 0
    for r in relations:
        if not isinstance(r, dict) or set(r) != FIELDS:
            raise ValueError("INVALID_RELATION_FIELDS")
        name = _concept(r["subject"])
        if _concept(r["subject_surface"]) != name:
            raise ValueError("SUBJECT_IDENTITY_MISMATCH")
        evidence = r["evidence"]
        if not isinstance(evidence, str) or not 12 <= len(evidence) <= 384 or any(ord(c) < 32 for c in evidence):
            raise ValueError("INVALID_EVIDENCE")
        roles = {"subject": name, "subject_surface": r["subject_surface"],
                 "number": r["number"], "predicate": r["predicate"],
                 "object": r["object_surface"], "object_surface": r["object_surface"],
                 "origin": "teacher_relation_v1"}
        if r["link"] is not None:
            link = _concept(r["link"])
            if _concept(r["object_surface"]) != link:
                raise ValueError("LINK_IDENTITY_MISMATCH")
            roles["linked_concept"] = link
        # Existing grammar is authoritative, before any memory mutation.
        parse_plan(json.dumps({"title": name, "sections": [
            {"heading": "Relação", "claims": [_claim(roles)]}]}))
        proposals.append({"kind": "relation", "roles": roles, "gloss": "",
                          "start": offset, "end": offset + len(evidence)})
        parts.append(evidence)
        offset += len(evidence) + 1
    return index.ingest(SCOPE, kind="document", reference=PREFIX + lesson_id,
                        label="Propostas de professor (laboratório)", text="\n".join(parts),
                        proposals=proposals)


def compose(index, topic, check=lambda: None, *, reference=None):
    """Retrieve relation units and follow only explicit, taught concept links.

    No text replay, embeddings, model call, new fact, or identity inference.
    """
    root = _concept(topic)
    queue = deque([(root, 0)])
    visited, seen, sections, refs, missing = set(), set(), [], [], []
    started = time.perf_counter()
    while queue and len(visited) < MAX_CONCEPTS and len(refs) < MAX_CLAIMS:
        check()
        subject, depth = queue.popleft()
        if subject in visited:
            continue
        visited.add(subject)
        rows = index.query(SCOPE, subject, role="subject", limit=32, source_kind="document")
        groups = {}
        for row in rows:
            check()
            if reference is not None and row["reference"] != reference:
                continue
            roles = row["roles"]
            if (row["kind"] != "relation" or not row["reference"].startswith(PREFIX)
                    or roles.get("origin") != "teacher_relation_v1"
                    or roles.get("subject") != subject):
                continue
            if len(refs) >= MAX_CLAIMS:
                break
            q = _claim(roles)
            key = (canonical(q["subject"]), q["predicate"], canonical(q["object"]))
            if key in seen:
                continue
            evidence = index.evidence(SCOPE, row["unit_id"])
            if not evidence:
                continue
            # Headings obey the existing fragment contract (no colon).
            # Long concept names remain intact in claims, not truncated into aliases.
            heading = HEADINGS[q["predicate"]] if depth == 0 else (
                "Conceito " + subject if len(subject) <= 71
                else "Conceito relacionado " + str(len(visited)))
            if heading not in groups and len(sections) + len(groups) >= 8:
                continue
            group = groups.setdefault(heading, [])
            if len(group) >= 6:
                continue
            group.append(q)
            seen.add(key)
            refs.append({"unit_id": row["unit_id"], "source_id": row["source_id"],
                         "reference": row["reference"], "subject": subject,
                         "predicate": q["predicate"], "object": q["object"],
                         "evidence": evidence})
            link = roles.get("linked_concept")
            if depth < 2 and link and link not in visited:
                queue.append((link, depth + 1))
        if not groups:
            missing.append(subject)
            if depth == 0:
                return None
        sections.extend({"heading": h, "claims": claims} for h, claims in groups.items())
    if not sections:
        return None
    plan = parse_plan(json.dumps({"title": root.capitalize(), "sections": sections}, ensure_ascii=False))
    planning = time.perf_counter() - started
    start = time.perf_counter()
    body, spans = realize(plan, check)
    realization = time.perf_counter() - start
    start = time.perf_counter()
    verified = verify_realization(plan, body, spans, check)
    verification = time.perf_counter() - start
    if not verified or len(spans) != len(refs):
        raise PlanError("TAUGHT_REALIZATION_MISMATCH")
    omitted = sorted({name for name, _ in queue if name not in visited})
    return {"body": body, "plan": plan, "references": refs,
            "planning_s": planning, "realization_s": realization,
            "verification_s": verification, "surface_verified": True,
            "facts_verified": False, "missing_concepts": sorted(set(missing + omitted)),
            "claims": len(refs), "concepts": len(visited),
            "mechanism_claims": sum(r["predicate"] in ("enables", "causes", "uses", "contributes_to")
                                    for r in refs),
            "words": measure(body, max(planning + realization + verification, 1e-9))["words"]}


def question_topic(question):
    from moac_discourse import mechanism_request
    from moac_vehicle import definition_topic, explanation_topic
    mechanism = mechanism_request(question)
    if mechanism:
        return mechanism["topic"], True
    topic = definition_topic(question) or explanation_topic(question)
    return (topic, False) if topic else None


def reviewed_lesson_path(root=None):
    """Resolve the reviewed local lesson, without creating any memory."""
    if not (os.getenv("BRAINNET_MINIMAL") == "1" and os.getenv("BRAINNET_CONTROL_SESSION")
            and len(os.getenv("BRAINNET_SUPERVISOR_TOKEN", "")) >= 32):
        return None
    root = Path(root or Path(__file__).resolve().parents[1]).resolve()
    path = root / "DATA" / "teacher-writing" / "hmem_test.db"
    if not path.is_file() or path.resolve() != path:
        return None
    return path


def recall_lesson(question, check, *, root=None):
    """Reuse the reviewed lesson; explicit lab selection remains chat-only."""
    path = os.getenv("BRAINNET_TEACHER_WRITING_LAB")
    if path:
        return chat_explanation(path, question, check)
    path = reviewed_lesson_path(root)
    if path is None:
        return None
    return chat_explanation(path, question, check, reference=PREFIX + "interface-actions-v1")


def planning_relations(index, request, check=lambda: None, *, reference, limit=8):
    """Bounded subject retrieval, not sense resolution or action selection.

    Reuse persisted relations from the procedural writing path. Exact mention
    matches nominate candidates; the interpreter must resolve their senses.
    Return attributed relations, not raw lesson passages or instructions.
    """
    import unicodedata
    if not isinstance(request, str) or not 1 <= len(request) <= 1800:
        return ()
    if type(limit) is not int or not 1 <= limit <= 12:
        raise ValueError("INVALID_PLANNING_LIMIT")
    def words(value):
        folded = unicodedata.normalize("NFC", value.casefold())
        return tuple("".join(c if c.isalnum() else " " for c in folded).split())
    tokens = words(request)
    if not tokens or len(tokens) > 150:
        return ()
    check()
    graph = index.graph(SCOPE, limit=160)
    nodes = {node["id"]: node["label"] for node in graph["nodes"]
             if node["kind"] == "concept"}
    matches = []
    for edge in graph["edges"]:
        if (edge.get("reference") != reference or edge.get("origin") != "document"
                or edge.get("label") not in HEADINGS):
            continue
        subject, obj = nodes.get(edge["source"]), nodes.get(edge["target"])
        if not subject or not obj:
            continue
        term = words(subject)
        if not term or len(term) > len(tokens):
            continue
        if any(tokens[i:i+len(term)] == term for i in range(len(tokens)-len(term)+1)):
            matches.append((len(term), subject, edge, obj))
    matches.sort(key=lambda row: -row[0])
    result, seen = [], set()
    for _, subject, edge, obj in matches:
        check()
        key = (subject, edge["label"], obj)
        if key in seen:
            continue
        if not index.evidence(SCOPE, edge["evidence_id"]):
            continue
        seen.add(key)
        result.append({"subject": subject, "predicate": edge["label"],
                       "object": obj, "evidence_id": edge["evidence_id"],
                       "origin": "TAUGHT_PROPOSAL", "facts_verified": False})
        if len(result) == limit:
            break
    return tuple(result)


def reviewed_planning_relations(request, check=lambda: None, *, root=None):
    path = reviewed_lesson_path(root)
    if path is None:
        return ()
    try:
        return planning_relations(lab_index(path, read_only=True), request, check,
                                  reference=PREFIX + "interface-actions-v1")
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        return ()


def chat_explanation(path, question, check=lambda: None, *, reference=None):
    """Opt-in ordinary chat route: not a command or an answer cache."""
    request = question_topic(question)
    if not request:
        return None
    topic, mechanism = request
    try:
        result = compose(lab_index(path, read_only=True), topic, check, reference=reference)
    except (OSError, sqlite3.Error, ValueError, PlanError):
        return None
    if result is None:
        return None
    # Structural coverage is not a proof of explanatory sufficiency.
    incomplete = mechanism or bool(result["missing_concepts"])
    reply = result["body"] + "\n\n*Composição procedural de relações ensinadas no laboratório. Propostas do professor, sem validação factual independente.*"
    if incomplete:
        reply += "\n\n*A profundidade ou completude da explicação ainda não foi demonstrada.*"
    return {"status": "INCOMPLETE" if incomplete else "VEHICLE_READY", "reply": reply,
            "logs": [], "dispatched": False, "goal_verified": False,
            "semantic_learning_blocked": True, "moac_diagnostic": True,
            "chat_vehicle": {"mode": "auto", "path": "VEHICLE_TAUGHT_RELATIONS",
                             "planning_s": result["planning_s"],
                             "realization_s": result["realization_s"],
                             "verification_s": result["verification_s"],
                             "retrieved_relations": result["claims"],
                             "vehicle_words": result["words"],
                             "concepts": result["concepts"],
                             "surface_verified": True, "facts_verified": False},
            "teacher_writing": {k: v for k, v in result.items() if k not in ("body", "plan")}}
