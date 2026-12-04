from unittest.mock import patch
from research_sources import research_term,select_article,entity_key

def row(title,idx=1):
    return {"title":title,"rank":idx,"url":"https://pt.wikipedia.org/?oldid=1",
            "extract":"Trecho da fonte pública."}

def test_title_identity_and_article_question():
    assert research_term("o que é um lápis?")=="lápis"
    assert research_term("O que significa uma sinapse?")=="sinapse"
    assert select_article("lápis",[row("Lápis-lazúli")]) is None
    assert select_article("lápis",[row("Lápis-lazúli"),row("Lápis",2)])["title"]=="Lápis"
    assert select_article("lápis",[row("Lápis"),row("Lápis")]) is None
    assert entity_key("Lápis")!=entity_key("Lápis-lazúli")

def test_bridge_rejects_unrelated_source_before_learning():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._kernel.minimal_mode=True;b._active_workspace_chat="trial"
    with patch("research_sources.cached_wikipedia_extracts",return_value=([row("Lápis-lazúli")],False)):
        r=b.send_command("/pesquise lápis")
    assert r["status"]=="SOURCE_IDENTITY_UNCONFIRMED"
    assert "Lápis-lazúli" in r["reply"]
    assert "sources" not in r
    assert r["moac"]["candidate_relations"]==0
