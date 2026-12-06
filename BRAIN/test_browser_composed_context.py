from situated_web_intent import internal_browser_sequence,anaphoric_click
from browser_link_grounding import link_reference_identity

def test_open_search_and_click_composition():
    for query in ('gemini','biblioteca pública','neuroplasticidade'):
        result=internal_browser_sequence('abra o navegador interno e pesquise '+query+' clique no primeiro link')
        assert result['query']==query
        assert result['ordinal']['rank']==1 and result['ordinal']['action']=='follow_link'
    assert internal_browser_sequence('abra o navegador interno e pesquise gemini')['ordinal'] is None
    assert internal_browser_sequence('abra o navegador interno e aperte no primeiro link')['query'] is None

def test_reject_extra_effect_or_negation():
    for text in ('não abra o navegador interno e pesquise gemini','abra o navegador interno e pesquise gemini clique no primeiro link e envie dados','abra o navegador interno e pesquise senha'):
        assert internal_browser_sequence(text) is None

def test_explicit_anaphora_only():
    assert anaphoric_click('clique nele')
    assert anaphoric_click('aperte nela')
    assert not anaphoric_click('não clique nele')
    assert not anaphoric_click('ele clicou nele')
    assert not anaphoric_click('clique nele?')

def test_reference_identity_includes_href_and_label():
    target={'href':'https://example.org/','label':'Example'}
    assert link_reference_identity(target)!=link_reference_identity({**target,'href':'https://other.example.org/'})
    assert link_reference_identity(target)!=link_reference_identity({**target,'label':'Other'})
