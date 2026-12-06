"""Scope negotiation tests; no browser or model is executed."""
from internal_browser import scoped_search_goal,search_scope

def test_search_scope_and_typo():
    g=scoped_search_goal("no ggogle pesquise chat gpt")
    assert g["engine"]=="google" and g["query"]=="chat gpt"
    assert g["engine_correction"]=="ggogle"
    assert search_scope(g,"ask",False)=="ask"
    assert search_scope(g,"internal",False)=="interno"
    assert search_scope(g,"ask",True)=="interno"
    e=scoped_search_goal("no navegador externo no google pesquise chat gpt")
    assert search_scope(e,"internal",True)=="externo"
    assert scoped_search_goal("no google pesquise minha senha") is None
    assert scoped_search_goal("no google pesquise x e clique no primeiro link") is None

def test_explicit_compound():
    g=scoped_search_goal("no navegador interno abra o google e pesquise neuroplasticidade")
    assert g["compound"] and g["scope"]=="interno"
    assert g["query"]=="neuroplasticidade"


def test_two_edit_engine_requires_confirmation_even_with_default():
    g=scoped_search_goal("No ggoge pesquise neuroplasticidade")
    assert g["engine"]=="google" and g["query"]=="neuroplasticidade"
    assert g["engine_correction"]=="ggoge" and g["needs_engine_confirmation"]
    assert search_scope(g,"internal",True)=="ask"
    assert scoped_search_goal("no abcdxyz pesquise aves") is None
    assert scoped_search_goal("no google pesquise por que chove")["query"]=="por que chove"


def test_browser_descriptions_share_the_same_capability():
    from internal_browser import browser_open_intent,natural_internal_navigation
    for label in ('interno','local','loca','inteno','integrado','embutido'):
        command='abra o navegador '+label
        assert browser_open_intent(command)=='internal'
        assert natural_internal_navigation(command)=='/navegador'
    assert browser_open_intent('abra o navegador externo')=='external'
    for command in ('abra o navegador exteno','abra o navegador remoto','não abra o navegador local','abra o arquivo local','abra o navegador local?'):
        assert browser_open_intent(command) is None


def test_browser_description_composes_with_search_and_order():
    from situated_web_intent import internal_browser_sequence
    for label in ('local','loca','interno','integrado','embutido'):
        for query in ('gemini','fotossíntese','história local'):
            simple=internal_browser_sequence('abra o navegador '+label+' e pesquise '+query)
            assert simple['query']==query and simple['ordinal'] is None
            composed=internal_browser_sequence('abra o navegador  '+label+' e pesquise '+query+' clique no primeiro link')
            assert composed['query']==query and composed['ordinal']['rank']==1
    assert internal_browser_sequence('abra o navegador externo e pesquise gemini') is None
    assert internal_browser_sequence('não abra o navegador local e pesquise gemini') is None


def test_explicit_local_search_scope_preserves_literal_query():
    for description in ('local','integrado','embutido'):
        g=scoped_search_goal('no navegador '+description+' pesquise história local')
        assert g['scope']=='interno' and g['query']=='história local'
        g=scoped_search_goal('pesquise história local no navegador '+description)
        assert g['scope']=='interno' and g['query']=='história local'
