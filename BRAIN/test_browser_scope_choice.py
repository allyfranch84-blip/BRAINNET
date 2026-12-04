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
