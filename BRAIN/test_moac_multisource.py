"""Bounded multi-source acquisition; no live network or operational database."""
import sqlite3
from moac_focus import CognitiveFocus
from moac_semantic import public_source_batches, source_candidates
from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE


def article(title, number, extract=None):
    return {"title":title,"url":f"https://pt.wikipedia.org/?oldid={number}",
            "extract":extract or f"{title} é uma categoria experimental."}


def receipt(sources, reply="Pesquisa pública"):
    return {"status":"SOURCES_FOUND","reply":reply,"sources":sources,
            "research_origin":"wikipedia_extracts"}


def budget(task="task-a"):
    return {"task_id":task,"inflight":0,"inference_calls_used":0}


def adapter(index):
    def call(action,scope,a,b):
        if action=="store":
            return index.ingest_public(PUBLIC_SCOPE,a,b,origin_scope=scope)["added"]
        return index.recall_public(PUBLIC_SCOPE,a,b)
    return call


def test_multisource_independent_subjects_bounds_and_duplicates():
    rows=[article("Alfa",1),article("Beta",2),article("Alfa",1),
          article("Gama",3),article("Delta",4)]
    groups,report=public_source_batches(rows,"candidate:test")
    assert [r["title"] for r,_ in groups]==["Alfa","Beta","Gama"]
    assert report["sources_examined"]==4
    assert report["sources_duplicate"]==1
    assert report["sources_outside_budget"]==1
    assert all(c.source_url==r["url"] and c.source_title==r["title"]
               for r,cs in groups for c in cs)
    assert len(source_candidates(rows,"candidate:test")[0])==1


def test_invalid_first_source_does_not_block_second():
    bad=article("Alfa",1)
    bad["url"]="https://invalid.example/?oldid=1"
    groups,report=public_source_batches([bad,article("Beta",2)],"candidate:test")
    assert len(groups)==1 and groups[0][0]["title"]=="Beta"
    assert report["filtered"]==1


def test_real_index_multi_source_survives_new_focus_and_chat_deletion(tmp_path):
    db=tmp_path/"memory.db"
    ix=ConceptualIndex(db)
    f=CognitiveFocus(durable_public=adapter(ix))
    sources=[article("Alfa",1),article("Beta",2)]
    f.observe_task(receipt(sources),budget(),chat_scope="chat-a")
    assert f.snapshot()["counts"]["durable_units_added"]==2
    assert f.snapshot()["facts_promoted"]==0
    f.forget_scope("chat-a")
    ix.delete_scope("chat-a")
    fresh=CognitiveFocus(durable_public=adapter(ConceptualIndex(db)))
    for source in sources:
        rows=fresh.recall_candidates(source["title"],"chat-b",include_origin=True)
        assert len(rows)==1 and rows[0].source_url==source["url"]
        assert rows[0].source_span==source["extract"]
    with sqlite3.connect(db) as con:
        assert con.execute("SELECT COUNT(*) FROM hmem_concept_sources").fetchone()[0]==2
        assert con.execute("SELECT COUNT(*) FROM hmem_concept_units").fetchone()[0]==2


def test_revisions_are_inspected_separately_not_merged_in_chat(tmp_path):
    ix=ConceptualIndex(tmp_path/"memory.db")
    f=CognitiveFocus(durable_public=adapter(ix))
    first=article("Banco",10,"Banco é um assento.")
    second=article("Banco",11,"Banco é uma instituição financeira.")
    f.observe_task(receipt([first,second]),budget(),chat_scope="chat-a")
    ram=f.recall_candidates("banco","chat-a",include_origin=True)
    assert len(ram)==1 and ram[0].source_url==first["url"]
    fresh=CognitiveFocus(durable_public=adapter(ix))
    durable=fresh.recall_candidates("banco","chat-b",include_origin=True)
    assert len(durable)==1
    groups=ix.recall_public_evidence(PUBLIC_SCOPE,"banco","candidate:test")
    assert len(groups)==2
    assert {g["reference"] for g in groups}=={first["url"],second["url"]}
    assert len({g["source_id"] for g in groups})==2
    assert all(g["facts_verified"] is False and len(g["candidates"])==1 for g in groups)
    assert len(ix.recall_public_evidence(PUBLIC_SCOPE,"banco","candidate:test",max_sources=1))==1


def test_store_failure_does_not_block_other_sources():
    calls=[]
    def store(action,scope,source,candidates):
        calls.append(source["title"])
        if source["title"]=="Alfa":
            raise OSError("test failure")
        return len(candidates)
    f=CognitiveFocus(durable_public=store)
    f.observe_task(receipt([article("Alfa",1),article("Beta",2)]),budget(),chat_scope="chat-a")
    assert calls==["Alfa","Beta"]
    counts=f.snapshot()["counts"]
    assert counts["durable_sources_failed"]==1 and counts["durable_units_added"]==1


def test_no_source_receipt_no_persistence():
    f=CognitiveFocus(durable_public=lambda *args: (_ for _ in ()).throw(AssertionError("unexpected write")))
    r=receipt([article("Alfa",1)])
    del r["research_origin"]
    f.observe_task(r,budget(),chat_scope="chat-a")
    assert f.snapshot()["semantic_diagnostic"]["last"]=="SOURCE_RECEIPT_MISSING"
    assert f.snapshot()["counts"]["durable_sources_attempted"]==0
