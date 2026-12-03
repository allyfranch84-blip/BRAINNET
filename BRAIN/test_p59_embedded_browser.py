import pytest
from unittest.mock import Mock
from embedded_browser import viewport_bounds,allowed_navigation,tab_id,EmbeddedBrowser

def test_native_bounds_respect_dpi_and_viewport():
    assert viewport_bounds([.2,.15,.9,.95],1600,900)==(320,135,1120,720)
    with pytest.raises(ValueError):viewport_bounds([0,0,1.1,1],1600,900)
    with pytest.raises(ValueError):viewport_bounds([0,0,.001,.001],1600,900)

@pytest.mark.parametrize('url',['http://example.com','http://127.0.0.1:5198/','https://localhost/','file:///C:/x','https://192.168.1.1/','javascript:alert(1)'])
def test_block_nonpublic_navigation(url):
    assert not allowed_navigation(url)

def test_public_https_navigation():
    assert allowed_navigation('https://pt.wikipedia.org/wiki/Brasil')

def test_tab_id():
    assert tab_id('web-'+'a'*32)
    with pytest.raises(ValueError):tab_id('../other')

def test_browser_chat_requests_tab_not_process(monkeypatch):
    from test_v97r22_production import make_bridge
    import internal_browser
    monkeypatch.setattr(internal_browser,'open_browser',Mock(side_effect=AssertionError('no separate process')))
    b=make_bridge()
    result=b._send_command_impl('/navegador abrir https://pt.wikipedia.org/')
    assert result['status']=='TAB_REQUESTED'
    assert result['browser_tab']['url']=='https://pt.wikipedia.org/'
    assert not result['dispatched']
    internal_browser.open_browser.assert_not_called()


def test_close_is_idempotent_and_tombstones_identity():
    browser=EmbeddedBrowser(None)
    key='web-'+'a'*32
    browser._close(key)
    browser._close(key)
    assert key in browser.closed and not browser.tabs


def test_start_page_descriptor_does_not_request_network():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    result=b._send_command_impl('/navegador')
    assert result['browser_tab']=={'url':''}
    assert not result['dispatched']

def test_adapter_parses_only_current_document():
    import json
    from browser_dom_adapter import parse_observation
    url='https://example.com/'
    raw=json.dumps({'url':url,'title':'Example','text_excerpt':'Public text','links':[{'title':'local','url':'http://localhost/'},{'title':'public','url':'https://example.org/'}]})
    result=parse_observation(raw,url)
    assert result['status']=='OBSERVED' and len(result['links'])==1
    with pytest.raises(ValueError):parse_observation(raw,'https://other.example.com/')


@pytest.mark.parametrize('command,url',[
    ('/navegar IBGE','https://www.ibge.gov.br/'),
    ('/navegar wikipédia','https://pt.wikipedia.org/'),
    ('/navegador google','https://www.google.com/'),
    ('/navegador duckduckgo','https://duckduckgo.com/'),
    ('/navegar economia brasileira','https://www.google.com/search?q=economia+brasileira')])
def test_navigation_aliases_route_without_external_browser(command,url):
    from test_v97r22_production import make_bridge
    b=make_bridge()
    result=b._send_command_impl(command)
    assert result['status']=='TAB_REQUESTED' and result['browser_tab']['url']==url
    assert not result['dispatched']

def test_invalid_navigation_scheme_is_not_external_fallback():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    result=b._send_command_impl('/navegar file:///C:/secret')
    assert result['status']=='TARGET_REQUIRED' and 'browser_tab' not in result


@pytest.mark.parametrize('command,url',[
 ('abra o google no navegador interno','https://www.google.com/'),
 ('Acesse a Wikipédia no seu navegador interno','https://pt.wikipedia.org/'),
 ('abra o navegador interno',''),
 ('pesquise neuroplasticidade no navegador interno','https://www.google.com/search?q=neuroplasticidade')])
def test_natural_browser_intent_precedes_motor(command,url):
    from test_v97r22_production import make_bridge
    bridge=make_bridge()
    # A shell request needs a graphical host, even before a native tab exists.
    # make_bridge() deliberately constructs a headless bridge by default.
    bridge._window=object()
    bridge._budgeted_conversation=Mock(side_effect=AssertionError('grounded browser request needs no model'))
    result=bridge._send_command_impl(command)
    assert result['status']=='TAB_REQUESTED' and result['browser_tab']['url']==url
    assert not result['dispatched']
    bridge._budgeted_conversation.assert_not_called()
    if result.get('browser_goal'):
        assert result['browser_goal']['method']=='CREATE_TAB_AND_NAVIGATE'
        assert result['browser_goal']['goal_verified'] is False

@pytest.mark.parametrize('command',[
    'abra o google no navegador interno',
    'Acesse a Wikipédia no seu navegador interno'])
def test_natural_destination_without_graphical_host_is_not_dispatched(command):
    from test_v97r22_production import make_bridge
    bridge=make_bridge()
    assert bridge._window is None
    bridge._budgeted_conversation=Mock(side_effect=AssertionError('missing host is a capability issue'))
    result=bridge._send_command_impl(command)
    assert result['status']=='TARGET_REQUIRED'
    assert result['code']=='BROWSER_CONTEXT_UNCONFIRMED'
    assert result['browser_goal']['method']=='CAPABILITY_UNCONFIRMED'
    assert not result['browser_goal']['goal_verified']
    assert not result['dispatched'] and 'browser_tab' not in result
    bridge._budgeted_conversation.assert_not_called()

def test_natural_browser_route_conservative():
    from internal_browser import natural_internal_navigation
    assert natural_internal_navigation('como abrir o Google no navegador interno?') is None
    assert natural_internal_navigation('não abra o Google no navegador interno') is None
    assert natural_internal_navigation('abra o google e envie dados no navegador interno') is None
    assert natural_internal_navigation('abra o Paint') is None

def test_active_browser_control_requests_without_claiming_completion():
    from test_v97r22_production import make_bridge
    b=make_bridge()
    b._embedded_browser=Mock(active='web-'+'a'*32)
    b._embedded_browser.call.return_value={'ok':True,'status':'LOADING'}
    r=b._send_command_impl('/navegador ir IBGE')
    b._embedded_browser.call.assert_called_once_with('navigate','web-'+'a'*32,{'url':'https://www.ibge.gov.br/'})
    assert r['status']=='BROWSER_REQUESTED' and not r['dispatched']
    b._embedded_browser.active=None
    assert b._send_command_impl('/navegador voltar')['status']=='TARGET_REQUIRED'


def test_natural_current_tab_command_does_not_open_new_tab():
    from internal_browser import natural_internal_navigation,active_navigation_intent
    assert natural_internal_navigation('acesse o IBGE nesta aba')=='/navegador ir IBGE'
    assert natural_internal_navigation('recarregue a página no navegador interno')=='/navegador recarregar'
    assert active_navigation_intent('/navegador recarregar')==('reload',{})


def test_contextual_search_on_confirmed_google_tab():
    from test_v97r22_production import make_bridge
    from unittest.mock import Mock
    b=make_bridge()
    b._embedded_browser=Mock()
    b._embedded_browser.call.side_effect=[
        {'ok':True,'scope':'INTERNAL_BROWSER','tab_id':'web-'+'a'*32,'url':'https://www.google.com/','generation':4,'status':'LOADED'},
        {'ok':True,'status':'LOADING'}]
    b._budgeted_conversation=Mock(side_effect=AssertionError('no inference'))
    result=b._send_command_impl('no google pesquise como funciona uma cadeira')
    assert result['status']=='BROWSER_REQUESTED'
    b._embedded_browser.call.assert_called_with('navigate','web-'+'a'*32,{'url':'https://www.google.com/search?q=como+funciona+uma+cadeira','expected_url':'https://www.google.com/','expected_generation':4})
    b._budgeted_conversation.assert_not_called()

def test_context_search_rejects_wrong_or_unready_target():
    from test_v97r22_production import make_bridge
    from unittest.mock import Mock
    b=make_bridge();b._embedded_browser=Mock()
    b._embedded_browser.call.return_value={'ok':True,'scope':'INTERNAL_BROWSER','status':'LOADED','url':'https://example.org/'}
    assert b._send_command_impl('no google pesquise cadeira')['status']=='TARGET_REQUIRED'
    assert b._embedded_browser.call.call_count==1
    b._browser_scope_hint='EXTERNAL_REQUESTED'
    assert b._send_command_impl('no google pesquise cadeira')['status']=='TARGET_REQUIRED'
    assert b._embedded_browser.call.call_count==1

def test_contextual_search_only_explicit_verbs():
    from internal_browser import contextual_search_intent,search_engine_for_url,explicit_external_navigation
    assert contextual_search_intent('no google pesquise como funciona uma cadeira')==('google','como funciona uma cadeira')
    assert contextual_search_intent('como funciona uma cadeira?') is None
    assert contextual_search_intent('pesquise cadeira e envie uma mensagem') is None
    assert search_engine_for_url('https://www.google.com.example.org/') is None
    assert explicit_external_navigation('abra o google no navegador externo')=='https://www.google.com/'


@pytest.mark.parametrize('command,url',[
 ('abra o google','https://www.google.com/'),
 ('acesse a Wikipédia','https://pt.wikipedia.org/'),
 ('abra www.ibge.gov.br','https://www.ibge.gov.br/')])
def test_contextual_website_from_local_start(command,url):
    from test_v97r22_production import make_bridge
    from BRAINNET import _shell_browser_for_command
    b=make_bridge();key='web-'+'a'*32
    b._embedded_browser=Mock()
    marker=_shell_browser_for_command.set({'tab_id':key,'local_start':True})
    try:r=b._send_command_impl(command)
    finally:_shell_browser_for_command.reset(marker)
    assert r['status']=='BROWSER_REQUESTED'
    assert r['browser_navigation']=={'tab_id':key,'url':url,'expected_local_start':True}
    assert 'browser_tab' not in r
    b._embedded_browser.call.assert_not_called()

def test_contextual_website_native_scope_revalidated():
    from test_v97r22_production import make_bridge
    b=make_bridge();key='web-'+'a'*32
    b._embedded_browser=Mock()
    b._embedded_browser.call.side_effect=[
        {'ok':True,'scope':'INTERNAL_BROWSER','tab_id':key,'url':'https://www.google.com/','generation':2,'status':'LOADED'},
        {'ok':True,'status':'LOADING'}]
    r=b._send_command_impl('abra o youtube')
    assert r['status']=='BROWSER_REQUESTED'
    b._embedded_browser.call.assert_called_with('navigate',key,{'url':'https://www.youtube.com/','expected_url':'https://www.google.com/','expected_generation':2})

def test_contextual_site_not_a_windows_application():
    from test_v97r22_production import make_bridge
    from internal_browser import contextual_site_intent,shell_browser_context
    b=make_bridge()
    assert b._send_command_impl('abra o google')['status']=='TARGET_REQUIRED'
    for command in ('abra o Paint','como abrir o Google?','não abra o Google','abra o Google e envie um texto'):
        assert contextual_site_intent(command) is None
    assert shell_browser_context({'tab_id':'../x','local_start':True}) is None

def test_search_from_empty_start_page_uses_same_tab():
    from test_v97r22_production import make_bridge
    from BRAINNET import _shell_browser_for_command
    b=make_bridge();key='web-'+'b'*32
    token=_shell_browser_for_command.set({'tab_id':key,'local_start':True})
    try:r=b._send_command_impl('pesquise no google neuroplasticidade')
    finally:_shell_browser_for_command.reset(token)
    assert r['browser_navigation']['url']=='https://www.google.com/search?q=neuroplasticidade'
    assert r['browser_navigation']['tab_id']==key
