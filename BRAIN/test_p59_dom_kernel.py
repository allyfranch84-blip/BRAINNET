import json
from unittest.mock import Mock
from browser_dom_adapter import parse_observation,document_evidence,observation_summary
from embedded_browser import EmbeddedBrowser

URL='https://example.org/article'
KEY='web-'+'a'*32

def observation():
    obs=parse_observation(json.dumps({'url':URL,'title':'Documento','blocks':[{'section':'Introdução','kind':'text','text':'Código 9183'}],'links':[],
        'coverage':{'scope':'top_document_open_shadow','nodes_scanned':100,'frames_skipped':2,'visual_regions':1}}),URL)
    obs['observation_id']='snapshot'
    return obs

def host():
    h=EmbeddedBrowser(None)
    row={'ready':True,'status':'LOADED','observe_url':URL,'observation':observation(),'control':Mock()}
    row['control'].CoreWebView2.Source=URL
    h.tabs[KEY]=row
    return h,row

def test_coverage_and_evidence():
    obs=observation()
    assert observation_summary(obs)['coverage']['frames_skipped']==2
    assert document_evidence(obs,'codigo')['blocks'][0]['text']=='Código 9183'
    assert document_evidence(obs,'missing')['status']=='NOT_FOUND_IN_OBSERVATION'

def test_hidden_tab_authorized_snapshot_and_revoke():
    h,row=host()
    assert h.active is None
    assert h._document_query(None,{'query':'9183'})['matches']==1
    row['observe_url']=None
    assert not h._document_query(KEY,{})['ok']

def test_changed_url_invalidates_snapshot():
    h,row=host()
    row['control'].CoreWebView2.Source='https://example.org/other'
    assert not h._document_query(KEY,{})['ok']

def test_ambiguous_target_needs_id():
    h,row=host()
    h.tabs['web-'+'b'*32]=row
    assert h._document_query(None,{})['status']=='TARGET_REQUIRED'

def test_chat_search_no_llm_or_raw_history():
    from test_v97r22_production import make_bridge
    h,row=host()
    b=make_bridge()
    b._embedded_browser=Mock()
    b._embedded_browser.call.side_effect=lambda action,key=None,payload=None:h._document_query(key,payload)
    b._budgeted_conversation=Mock(side_effect=AssertionError('no llm'))
    r=b._send_command_impl('/pagina buscar código')
    assert r['status']=='OBSERVED' and '9183' not in r['reply']
    assert r['document_evidence']['blocks'][0]['text']=='Código 9183'
    b._budgeted_conversation.assert_not_called()
