from unittest.mock import Mock
import pytest
from internal_browser import browser_open_intent,natural_internal_navigation
from browser_discovery import generic_browser_request
from browser_context_read import visible_read_intent,viewport_evidence,read_active_browser


@pytest.mark.parametrize('text',['abra o navegador','abra o naveagdor interno','pode abrir o navegadr','inicie um navegador interno'])
def test_browser_is_own_capability(text):
    assert browser_open_intent(text)=='internal'
    assert natural_internal_navigation(text)=='/navegador'


@pytest.mark.parametrize('text',['não abra o navegador','como abrir o navegador?','abra o navegador e envie dados','abra o Paint','abra o navegador extermo'])
def test_no_unsafe_typo_or_compound_action(text):
    assert browser_open_intent(text) is None


def test_external_stays_external():
    assert generic_browser_request('abra o navegador externo')
    assert natural_internal_navigation('abra o navegador externo') is None


@pytest.mark.parametrize('text',['o que está escrito?','o que você está vendo?','leia a página'])
def test_read_intent(text):
    assert visible_read_intent(text)


def test_viewport_evidence_is_bounded_and_deduplicated():
    evidence=viewport_evidence({'text':[{'rect':[0,10,20,30],'text':'texto visível'},
        {'rect':[0,20,20,40],'text':'texto visível'}]},'https://example.com/')
    assert evidence['status']=='OBSERVED'
    assert [b['text'] for b in evidence['blocks']]==['texto visível']


def context():
    return {'ok':True,'scope':'INTERNAL_BROWSER','status':'LOADED','tab_id':'web-'+'a'*32,
        'url':'https://example.com/','generation':5}


def test_contextual_read_requests_fresh_observation():
    ctx=context()
    host=Mock()
    host.call.side_effect=[{'ok':True,'status':'PENDING','request_id':'r'},
        {'ok':True,'status':'OBSERVED','blocks':[{'text':'observed'}]}]
    r=read_active_browser(host,ctx)
    assert r['blocks'][0]['text']=='observed'
    assert host.call.call_args_list[0].args==('visible_read_start',ctx['tab_id'],
        {'expected_url':ctx['url'],'expected_generation':5,'authorized':True})


def test_contextual_read_rejects_changed_target():
    ctx=context()
    host=Mock()
    host.call.side_effect=[{'ok':True,'status':'PENDING','request_id':'r'},
        {'ok':False,'status':'TARGET_CHANGED'}]
    assert read_active_browser(host,ctx)['status']=='TARGET_CHANGED'


def test_empty_dom_requests_ocr_but_no_claim_of_blank_screen():
    ctx=context();host=Mock()
    host.call.side_effect=[{'ok':True,'status':'PENDING','request_id':'r'},
        {'ok':True,'status':'EMPTY_SAMPLE'},ctx,{'ok':True},ctx,
        {'ok':True,'fusion':{'status':'OBSERVED_SAMPLE','ocr_rows':[{'text':'OCR visível'}]}}]
    r=read_active_browser(host,ctx)
    assert r['source']=='OCR_SAMPLE' and r['blocks'][0]['text']=='OCR visível'


def test_bridge_reads_page_instead_of_guessing_from_chat():
    from test_v97r22_production import make_bridge
    from BRAINNET import _shell_browser_for_command
    b=make_bridge();b._embedded_browser=Mock()
    ctx=context()
    b._embedded_browser.call.side_effect=[ctx,{'ok':True,'status':'PENDING','request_id':'r'},
        {'ok':True,'status':'OBSERVED','source':'DOM_VIEWPORT','blocks':[{'id':'1','section':'DOM','text':'Uma caneta'}]}]
    b._budgeted_conversation=Mock(side_effect=AssertionError('must not hallucinate'))
    token=_shell_browser_for_command.set({'tab_id':ctx['tab_id'],'local_start':False})
    try:r=b._send_command_impl('o que está escrito?')
    finally:_shell_browser_for_command.reset(token)
    assert r['status']=='OBSERVED' and r['document_evidence']['blocks'][0]['text']=='Uma caneta'
    b._budgeted_conversation.assert_not_called()
