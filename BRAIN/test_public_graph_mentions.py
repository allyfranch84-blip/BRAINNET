"""Source-scoped public graph and evidence-backed mention candidates."""
import sqlite3
from moac_conceptual_memory import ConceptualIndex, PUBLIC_SCOPE
from moac_semantic import source_candidates
from workspace_concept_projection import build_graph


def teach(ix,title,rev,body,alias=""):
    source={"title":title,"url":f"https://pt.wikipedia.org/?oldid={rev}",
            "extract":body}
    if alias:source.update(resolved_from=alias,identity_resolution="MEDIAWIKI_REDIRECT")
    cs,_=source_candidates([source],"candidate:test")
    assert cs
    return ix.ingest_public(PUBLIC_SCOPE,source,cs,origin_scope="chat-a")


def test_public_graph_links_stored_text_to_known_subject_without_writes(tmp_path):
    path=tmp_path/"memory.db"
    ix=ConceptualIndex(path)
    teach(ix,"Alfa",1,"Alfa é uma categoria. Uma observação menciona Beta.")
    teach(ix,"Beta",2,"Beta é um elemento.")
    with sqlite3.connect(path) as con:
        before=con.execute("SELECT COUNT(*) FROM hmem_concept_units").fetchone()[0]
    g=build_graph(ix,None,[],pdag_path=tmp_path/"pdag.db")
    nodes={n["id"]:n for n in g["nodes"]}
    links=[e for e in g["edges"] if e["status"]=="MENTION_CANDIDATE"]
    assert len(links)==1
    edge=links[0]
    assert nodes[edge["source"]]["label"]=="alfa"
    assert nodes[edge["target"]]["label"]=="beta"
    assert edge["evidence"]==" Uma observação menciona Beta."
    assert edge["reference"].endswith("oldid=1")
    assert "timestamp" not in edge and edge["facts_verified"] is False
    assert nodes[edge["target"]]["kind"]=="sense_candidate"
    assert any(n["kind"]=="relation_value" for n in nodes.values())
    with sqlite3.connect(path) as con:
        assert con.execute("SELECT COUNT(*) FROM hmem_concept_units").fetchone()[0]==before


def test_same_label_not_same_sense_and_ambiguous_mentions_abstain(tmp_path):
    ix=ConceptualIndex(tmp_path/"memory.db")
    teach(ix,"Banco",1,"Banco é um assento.")
    teach(ix,"Banco",2,"Banco é uma instituição financeira.")
    teach(ix,"Alfa",3,"Alfa é uma categoria. Alfa menciona banco.")
    g=ix.graph(PUBLIC_SCOPE)
    senses=[n for n in g["nodes"] if n["label"]=="banco" and n["kind"]=="sense_candidate"]
    assert len(senses)==2 and len({n["id"] for n in senses})==2
    assert not [e for e in g["edges"] if e["status"]=="MENTION_CANDIDATE"]


def test_alias_plural_and_no_substring_match(tmp_path):
    ix=ConceptualIndex(tmp_path/"memory.db")
    teach(ix,"Neurónio",1,"Neurónio é uma célula.",alias="neurônio")
    teach(ix,"Alfa",2,"Alfa é uma categoria. Alfa menciona neurônios.")
    teach(ix,"Beta",3,"Beta é uma categoria. Beta menciona superneurônios.")
    g=ix.graph(PUBLIC_SCOPE)
    labels={n["id"]:n["label"] for n in g["nodes"]}
    links={(labels[e["source"]],labels[e["target"]]) for e in g["edges"]
           if e["status"]=="MENTION_CANDIDATE"}
    assert links=={("alfa","neurónio")}


def test_corrupt_source_does_not_generate_mentions(tmp_path):
    path=tmp_path/"memory.db"
    ix=ConceptualIndex(path)
    teach(ix,"Alfa",1,"Alfa é uma categoria. Alfa menciona Beta.")
    teach(ix,"Beta",2,"Beta é um elemento.")
    with sqlite3.connect(path) as con:
        con.execute("UPDATE hmem_concept_sources SET compressed=? WHERE label=?",(b"bad","Alfa"))
    g=ix.graph(PUBLIC_SCOPE)
    assert g["association_source_errors"]==1
    assert not [e for e in g["edges"] if e["status"]=="MENTION_CANDIDATE"]
