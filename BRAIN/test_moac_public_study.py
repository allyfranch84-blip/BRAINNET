"""Source archival, evidence-bound study and shared role hypotheses (fixtures)."""
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from moac_semantic import public_source_batches
from moac_public_study import parse_study,render_study,compare_sources,map_associations,relation_topics
import json

def article(title,rev):
    return {"title":title,"url":f"https://pt.wikipedia.org/?oldid={rev}",
            "extract":f"Em contexto experimental, {title} regula a passagem de itens segundo condições."}

def study(source):
    return parse_study(source,json.dumps({"claims":[{"facet":"function","value":"controle de passagem",
        "claim":f"{source['title']} exerce regulação de trânsito de itens.",
        "evidence":source["extract"]}]},ensure_ascii=False))

def test_archive_without_relations_reopens(tmp_path):
    db=tmp_path/"hmem.db";source=article("Alfa",1)
    groups,_=public_source_batches([source],"candidate:test")
    assert len(groups)==1 and not groups[0][1]
    result=ConceptualIndex(db).ingest_public(PUBLIC_SCOPE,source,(),origin_scope="chat-a")
    assert result["added"]==0
    index=ConceptualIndex(db);index.delete_scope("chat-a")
    rows=index.public_sources("alfa")
    assert len(rows)==1 and rows[0]["extract"]==source["extract"] and rows[0]["claims"]==[]

def test_teacher_study_exact_evidence_idempotent_and_reusable(tmp_path):
    db=tmp_path/"hmem.db";source=article("Alfa",1);index=ConceptualIndex(db)
    index.ingest_public(PUBLIC_SCOPE,source,(),origin_scope="chat-a")
    claims=study(source)
    assert index.ingest_public_study(source,claims,origin_scope="chat-a")["added"]==1
    assert index.ingest_public_study(source,claims,origin_scope="chat-b")["added"]==0
    row=ConceptualIndex(db).public_sources("alfa")[0]
    assert row["claims"]==claims
    assert claims[0]["claim"] in render_study(row) and source["url"] in render_study(row)
    assert "regula a passagem de itens segundo condições" not in render_study(row)

def test_unanchored_claim_rejected():
    source=article("Alfa",1);claims=study(source);claims[0]["evidence"]="Trecho inventado e não recuperado."
    import pytest
    with pytest.raises(ValueError):parse_study(source,json.dumps({"claims":claims}))

def test_cross_source_roles_and_map(tmp_path):
    index=ConceptualIndex(tmp_path/"hmem.db")
    for title,rev in [("Alfa",1),("Beta",2)]:
        source=article(title,rev)
        index.ingest_public_study(source,study(source),origin_scope="chat-a")
    a=index.public_sources("alfa")[0];b=index.public_sources("beta")[0]
    result=compare_sources(a,b)
    assert result["facts_verified"] is False and result["association"]["shared"]==[("function","controle de passagem")]
    assert abs(result["association"]["fhrr"]-1)<1e-4
    assert abs(result["association"]["ghrr"]-1)<1e-4
    graph=index.graph(PUBLIC_SCOPE)
    edges=[e for e in graph["edges"] if e["status"]=="ANALOGY_CANDIDATE"]
    assert len(edges)==1 and edges[0]["reference"]!=edges[0]["target_reference"]
    assert edges[0]["facts_verified"] is False

def test_relational_question_and_no_shared_roles():
    assert relation_topics("Qual é a relação entre uma catraca e um firewall?")==("catraca","firewall")
    assert relation_topics("O que um firewall e uma membrana celular possuem em comum?")==("firewall","membrana celular")
    assert not relation_topics("Abra a porta e a janela")
    a={"source_id":"a","title":"A","url":"a","claims":[{"facet":"function","value":"x"}]}
    b={"source_id":"b","title":"B","url":"b","claims":[{"facet":"function","value":"y"}]}
    assert compare_sources(a,b) is None and map_associations({"a":a,"b":b})==[]


def test_shared_facet_hub_is_derived_and_domain_is_attributed(tmp_path):
    index=ConceptualIndex(tmp_path/"hmem.db")
    for title,rev,domain in [("Alfa",1,"campo a"),("Beta",2,"campo b")]:
        source=article(title,rev)
        claims=study(source)+[{"facet":"domain","value":domain,"claim":f"{title} pertence a um campo experimental.",
                               "evidence":source["extract"]}]
        index.ingest_public_study(source,claims,origin_scope="chat-a")
    graph=index.graph(PUBLIC_SCOPE)
    hubs=[n for n in graph["nodes"] if n["kind"]=="shared_facet_candidate"]
    assert len(hubs)==1 and hubs[0]["layer"]=="derived" and not hubs[0]["facts_verified"]
    assert {tuple(n["domains"]) for n in graph["nodes"] if "domains" in n}=={("campo a",),("campo b",)}
    links=[e for e in graph["edges"] if e["status"]=="SHARED_FACET_CANDIDATE"]
    assert len(links)==2 and all(e["target"]==hubs[0]["id"] and e["evidence"] for e in links)
    from workspace_concept_projection import build_graph
    projected=build_graph(index,None,[],pdag_path=tmp_path/"pdag.db")
    assert projected["layers"]["derived"]==1

def test_same_title_revisions_do_not_form_abstraction():
    from moac_public_study import shared_facet_hubs
    a=article("Alfa",1);b=article("Alfa",2)
    assert shared_facet_hubs({"a":{**a,"source_id":"a","claims":study(a)},
                              "b":{**b,"source_id":"b","claims":study(b)}})==([],[])

def test_render_removes_identical_claims_without_removing_evidence():
    s=article("Alfa",1);cs=study(s)
    assert render_study({**s,"claims":cs+cs}).count(cs[0]["claim"])==1
