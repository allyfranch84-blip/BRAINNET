import json
import sqlite3
from moac_conceptual_memory import ConceptualIndex,packed_signature
from moac_semantic import source_candidates
from moac_focus import CognitiveFocus

def test_shared_role_query_code_and_story_with_exact_evidence(tmp_path):
    db=tmp_path/"hmem_memory.db"; index=ConceptualIndex(db)
    code="if botao_x_pressionado:\n    aba.close()\n"
    story="Chapeuzinho foi à floresta e encontrou um lobo."
    p={"kind":"purpose","roles":{"operation":"fechar aba","goal":"fechar aba ao pressionar X","trigger":"botao_x_pressionado","entity":"aba"},
       "gloss":"Fechar a aba quando X for pressionado.","start":0,"end":len(code)}
    q={"kind":"event","roles":{"actor":"Chapeuzinho","action":"encontrar","object":"lobo","location":"floresta"},
       "gloss":"Chapeuzinho encontrou um lobo na floresta.","start":0,"end":len(story)}
    assert index.ingest("work",kind="code",reference="code:v1",label="Código",text=code,proposals=[p])["added"]==1
    assert index.ingest("work",kind="fiction",reference="book:v1",label="Cena",text=story,proposals=[q])["added"]==1
    assert index.ingest("work",kind="fiction",reference="book:v1",label="Cena",text=story,proposals=[q])["added"]==0
    reopened=ConceptualIndex(db)
    rows=reopened.query("work","lobo",role="object")
    assert len(rows)==1 and rows[0]["gloss"]==q["gloss"] and not rows[0]["facts_verified"]
    assert reopened.evidence("work",rows[0]["unit_id"])==story
    code_row=reopened.query("work","aba",role="entity")[0]
    assert reopened.evidence("work",code_row["unit_id"])==code
    assert not reopened.query("other","lobo")
    reopened.delete_scope("work")
    assert not reopened.query("work","lobo")
    assert reopened.evidence("work",rows[0]["unit_id"]) is None

def test_public_abstraction_survives_session_and_preserves_source(tmp_path):
    db=tmp_path/"hmem_memory.db";index=ConceptualIndex(db)
    source={"title":"Sinapse","url":"https://pt.wikipedia.org/?oldid=71101754",
        "extract":"Sinapses são zonas ativas de contato entre neurônios. Uma sinapse é composta por três grandes compartimentos: membrana da célula pré-sináptica, fenda sináptica e membrana pós-sináptica."}
    def adapter(action,scope,a,b):
        if action=="store":return index.ingest_public(scope,a,b)["added"]
        return index.recall_public(scope,a,b)
    f=CognitiveFocus(durable_public=adapter)
    f.observe_task({"status":"SOURCES_FOUND","reply":"Pesquisa pública","sources":[source],
        "research_origin":"wikipedia_extracts"},{"task_id":"a","inflight":0,"inference_calls_used":0},chat_scope="chat-a")
    assert f.snapshot()["counts"]["durable_units_added"]==4
    fresh=CognitiveFocus(durable_public=adapter)
    rows=fresh.recall_candidates("sinapse","chat-a",include_origin=True)
    assert len(rows)==4 and all(c.source_url==source["url"] for c in rows)
    assert not fresh.recall_candidates("sinapse","chat-b",include_origin=True)
    with sqlite3.connect(db) as con:
        assert con.execute("SELECT COUNT(*) FROM hmem_concept_sources").fetchone()[0]==1
        assert con.execute("SELECT COUNT(*) FROM hmem_concept_units").fetchone()[0]==4
    from moac_vehicle import memory_plan,realize
    plan,_,_=memory_plan("sinapse",rows)
    assert "fenda sináptica" in realize(plan)[0]

def test_query_does_not_decompress_and_signature_is_bounded(tmp_path,monkeypatch):
    import zlib
    from hyperdimensional import FHRRHyperdimensionalEngine
    from qfhrr_core import QFHRRHyperdimensionalEngine
    index=ConceptualIndex(tmp_path/"hmem_memory.db")
    text="A célula possui membrana."
    index.ingest("scope",kind="document",reference="doc:1",label="Documento",text=text,
        proposals=[{"kind":"relation","roles":{"subject":"célula","predicate":"has_part","object":"membrana"},
                    "gloss":"","start":0,"end":len(text)}])
    monkeypatch.setattr(zlib,"decompressobj",lambda *a: (_ for _ in ()).throw(AssertionError("source read")))
    rows=index.query("scope","membrana",role="object")
    assert len(rows)==1
    vsa=FHRRHyperdimensionalEngine(dimension=10000)
    packed=packed_signature(rows,vsa)
    phases,present=QFHRRHyperdimensionalEngine(dimension=10000).unpack_masked_v2(packed)
    assert len(packed)==5009 and len(phases)==10000 and present.all()

def test_bad_range_has_no_partial_source_write(tmp_path):
    import pytest
    index=ConceptualIndex(tmp_path/"hmem_memory.db")
    with pytest.raises(ValueError,match="INVALID_EVIDENCE_RANGE"):
        index.ingest("scope",kind="code",reference="code:1",label="Code",text="abc",
            proposals=[{"kind":"purpose","roles":{"operation":"x","goal":"y"},
                        "gloss":"x","start":0,"end":20}])
    assert not index.query("scope","x")

def test_deleted_chat_blocks_durable_adapter(tmp_path,monkeypatch):
    import workspace_chat_archive as archive
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    archive.save("chat-a",[{"role":"user","text":"Pergunta"}])
    assert archive.concept_scope_available("chat-a")
    archive.delete("chat-a")
    assert not archive.concept_scope_available("chat-a")
    from test_v97r22_production import make_bridge
    from unittest.mock import Mock
    b=make_bridge();b._kernel.vsa=object()
    b._get_kiwix_hmem=Mock(side_effect=AssertionError("deleted scope"))
    assert b._moac_durable_public("recall","chat-a","sinapse","candidate:test") is None
    b._get_kiwix_hmem.assert_not_called()


def test_forget_scope_removes_only_its_transient_candidates():
    f=CognitiveFocus()
    source={"title":"Sinapse","url":"https://pt.wikipedia.org/?oldid=71101754",
            "extract":"Sinapses são zonas ativas de contato entre neurônios."}
    for scope in ("a","b"):
        f.observe_task({"status":"SOURCES_FOUND","reply":"Pesquisa pública","sources":[source],
            "research_origin":"wikipedia_extracts"},{"task_id":scope,"inflight":0,"inference_calls_used":0},chat_scope=scope)
    f.forget_scope("a")
    assert not f.recall_candidates("sinapse","a")
    assert f.recall_candidates("sinapse","b")


def test_real_bridge_constructor_wires_durable_public_adapter():
    """Exercise constructor wiring without initializing Windows audio/UI."""
    import BRAINNET as mod
    from types import SimpleNamespace
    from unittest.mock import patch,Mock
    kernel=SimpleNamespace(vsa=object(),context_engine=object(),eye=object())
    with patch.object(mod,"AudioEar",return_value=Mock()), \
         patch.object(mod,"DigitalProprioceptionGate",return_value=Mock()), \
         patch.object(mod,"TheoryOfMindEngine",return_value=Mock()), \
         patch("global_proprioception.GlobalProprioception",return_value=Mock()), \
         patch("cognitive_reflection.ReflectionJournal.local",return_value=Mock()), \
         patch("project_conversation.ProjectConversation",return_value=Mock()), \
         patch("cognitive_context.CognitiveContext",return_value=Mock()), \
         patch("contextual_grounder.ContextualGrounder",return_value=Mock()):
        bridge=mod.BrainnetBridge(kernel)
    assert bridge._get_moac_focus().snapshot()["durable_public_adapter"] is True
    assert bridge._get_moac_focus()._durable_public==bridge._moac_durable_public
