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


def test_engine_prerequisite_is_not_search_payload():
    for engine,query in (('google','gemini'),('duckduckgo','neuroplasticidade'),('youtube','música clássica')):
        result=internal_browser_sequence('abra o navegador interno e pesquise '+engine+' no '+engine+' pesquise '+query)
        assert result['engine']==engine and result['query']==query and result['engine_prerequisite']
    result=internal_browser_sequence('abra o navegador interno e abra o google e pesquise células')
    assert result['query']=='células' and result['engine_prerequisite']
    assert internal_browser_sequence('abra o navegador interno e pesquise google')['query']=='google'


def test_unresolved_multiple_searches_not_one_query():
    from situated_web_intent import internal_browser_compound_scope
    for rest in ('pesquise história no google pesquise física','pesquise google no youtube pesquise gemini','pesquise google no google pesquise gemini pesquise física','pesquise google no google pesquise gemini e envie dados'):
        request='abra o navegador interno e '+rest
        assert internal_browser_compound_scope(request) is not None
        assert internal_browser_sequence(request) is None


def test_engine_prerequisite_with_ordinal():
    result=internal_browser_sequence('abra o navegador interno e pesquise google no google pesquise gemini clique no primeiro link')
    assert result['query']=='gemini' and result['ordinal']['rank']==1


def test_modal_permission_preserves_referent_not_extra_authority():
    for text in ('pode clicar nele','pode apertar nela','você pode clicar nele','clique nele'):
        assert anaphoric_click(text)
    for text in ('não pode clicar nele','pode clicar nele?','pode clicar nele e enviar dados','ele pode clicar nele','pode clicar neles'):
        assert not anaphoric_click(text)


def test_blocked_link_explains_authority_and_remaining_space():
    from browser_link_grounding import blocked_link_continuation
    probe={'ok':True,'status':'OBSERVED','links':[{'label':'Publicidade','url':'https://example.org/','box':[10,10,100,40],'sponsored':True}],'can_scroll_down':True}
    result=blocked_link_continuation(probe,1)
    assert result['link_rejection']=='sponsored'
    assert result['action_authorized'] is False
    assert result['selection_abstraction']['can_scroll_down'] is True
    assert 'mesmo com sua autorização' in result['reply']
    assert 'role para baixo no navegador interno' in result['reply']
    probe['can_scroll_down']=False
    assert 'role para baixo no navegador interno' not in blocked_link_continuation(probe,1)['reply']
