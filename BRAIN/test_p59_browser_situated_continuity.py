import json
from unittest.mock import Mock
from types import SimpleNamespace
from BRAINNET import _shell_browser_for_command
from test_v97r22_production import make_bridge

TAB='web-'+'a'*32

def output(action,target='',domain='',engine=''):
    return SimpleNamespace(text=json.dumps(dict(action=action,target=target,domain=domain,engine=engine)),finish_reason='stop')

def test_selected_initial_tab_wins_over_desktop():
    b=make_bridge()
    b._translate_desktop_goal=Mock(side_effect=AssertionError('wrong environment'))
    b._budgeted_conversation=Mock(return_value=output('navigate','gemini'))
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':True})
    try:r=b._send_command_impl('abra o gemini')
    finally:_shell_browser_for_command.reset(token)
    assert r['browser_navigation']['tab_id']==TAB and r['browser_goal']['goal']=='discover'

def test_compound_web_search_composes_final_destination():
    b=make_bridge()
    b._translate_desktop_goal=Mock(side_effect=AssertionError('wrong environment'))
    b._budgeted_conversation=Mock(return_value=output('navigate_search','gemini',engine='google'))
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':True})
    try:r=b._send_command_impl('no navegador interno abra o google e pesquise gemini')
    finally:_shell_browser_for_command.reset(token)
    assert r['browser_navigation']['url']=='https://www.google.com/search?q=gemini'

def test_unconfirmed_selected_tab_never_falls_into_desktop():
    b=make_bridge()
    b._translate_desktop_goal=Mock(side_effect=AssertionError('wrong environment'))
    b._budgeted_conversation=Mock(return_value=output('other_action'))
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':False})
    try:r=b._send_command_impl('clique no primeiro link')
    finally:_shell_browser_for_command.reset(token)
    assert r['status']=='TARGET_REQUIRED'

def test_explicit_desktop_goal_delegated_to_desktop_translator():
    b=make_bridge()
    b._budgeted_conversation=Mock(return_value=output('desktop_action'))
    b._translate_desktop_goal=Mock(return_value={'status':'TARGET_REQUIRED','reply':'desktop'})
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':True})
    try:r=b._send_command_impl('no Paint do Windows clique no pincel')
    finally:_shell_browser_for_command.reset(token)
    assert r['reply']=='desktop'


def test_ordinal_link_selection_uses_literal_rank():
    from situated_web_intent import parse_intent
    p={'action':'follow_result','target':'primeiro link','domain':'','engine':'','rank':'1'}
    assert parse_intent(json.dumps(p),'clique no primeiro link')['rank']==1
    assert parse_intent(json.dumps({**p,'rank':'2'}),'clique no primeiro link') is None

def observed_links():
    return {'ok':True,'status':'OBSERVED','scroll':[0,0],'links':[
        {'url':'https://first.example.org/','label':'First','box':[10,100,300,140]},
        {'url':'https://second.example.org/','label':'Second','box':[10,200,300,240]}]}

def test_link_resolution_requires_two_equal_observations():
    from browser_link_grounding import resolve_visible_link
    ctx={'kind':'NATIVE_TAB','tab_id':TAB,'url':'https://example.org/','generation':1,'status':'LOADED'}
    op=Mock(return_value=observed_links())
    r=resolve_visible_link(Mock(),ctx,1,results_only=True,operation=op)
    assert r['status']=='OBSERVED' and not r['action_authorized']
    assert r['target']['url']=='https://first.example.org/' and op.call_count==2
    a=observed_links();b=observed_links();b['links'][0]['url']='https://changed.example.org/'
    assert resolve_visible_link(Mock(),ctx,1,results_only=True,operation=Mock(side_effect=[a,b]))['status']=='TARGET_CHANGED'

def test_unsafe_first_link_is_not_silently_replaced():
    from browser_link_grounding import select_link
    a=observed_links();a['links'][0]['url']='javascript:alert(1)'
    assert select_link(a,1) is None


def test_ordinal_question_never_authorizes_follow():
    from situated_web_intent import parse_intent
    p={'action':'follow_result','target':'primeiro resultado','domain':'','engine':'','rank':'1'}
    intent=parse_intent(json.dumps(p),'Qual é o primeiro resultado de pesquisa?')
    assert intent['action']=='describe_result' and intent['rank']==1
    assert parse_intent(json.dumps(p),'Clique no primeiro resultado')['action']=='follow_result'

def test_reading_rank_never_navigates_even_when_model_proposes_it(monkeypatch):
    b=make_bridge();b._embedded_browser=Mock(active=TAB)
    ctx={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':TAB,'status':'LOADED','url':'https://example.org/','generation':1}
    b._embedded_browser.call.return_value=ctx
    p={'action':'follow_result','target':'primeiro resultado','domain':'','engine':'','rank':'1'}
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text=json.dumps(p),finish_reason='stop'))
    b._contextual_site_navigation=Mock(side_effect=AssertionError('read must never navigate'))
    op=Mock(return_value=observed_links())
    import browser_link_grounding as links
    original=links.inspect_visible_links
    monkeypatch.setattr(links,'inspect_visible_links',lambda *a,**kw:original(*a,**kw,operation=op))
    r=b._situated_web_request('Qual é o primeiro resultado de pesquisa?')
    assert r['status']=='OBSERVED' and 'First' in r['reply'] and not r['action_authorized']
    assert not r['dispatched']
    b._contextual_site_navigation.assert_not_called()
    b._embedded_browser.call.assert_called_once_with('active_context')
    assert op.call_args.args[2]=='link_probe'

def test_count_uses_read_only_fallback_on_invalid_model(monkeypatch):
    b=make_bridge();b._embedded_browser=Mock(active=TAB)
    b._embedded_browser.call.return_value={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':TAB,
        'status':'LOADED','url':'https://example.org/','generation':1}
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text='invalid',finish_reason='stop'))
    import browser_link_grounding as links
    original=links.inspect_visible_links
    monkeypatch.setattr(links,'inspect_visible_links',lambda *a,**kw:original(*a,**kw,operation=Mock(return_value=observed_links())))
    r=b._situated_web_request('Quantos resultados principais de pesquisa você consegue identificar?')
    assert r['status']=='OBSERVED' and r['browser_observation']['count']==2
    assert not r['browser_observation']['page_total_known'] and not r['action_authorized']
    b._embedded_browser.call.assert_called_once_with('active_context')

def test_report_cannot_authorize_navigation():
    from situated_web_intent import parse_intent
    p={'action':'follow_link','target':'primeiro link','domain':'','engine':'','rank':'1'}
    request='ele clicou no primeiro link agora quando mandei apenas observar e relatar'
    assert parse_intent(json.dumps(p),request)['action']=='describe_link'


def test_relation_fast_path_does_not_require_model():
    from situated_web_intent import direct_relation_intent
    assert direct_relation_intent('Qual é o segundo resultado de pesquisa?')['rank']==2
    assert direct_relation_intent('Quantos resultados principais de pesquisa você consegue identificar?')['action']=='inspect_results'
    assert direct_relation_intent('Clique no primeiro resultado de pesquisa.')['action']=='follow_result'
    assert direct_relation_intent('Clique no terceiro link')['rank']==3
    assert direct_relation_intent('Não clique no primeiro resultado') is None
    assert direct_relation_intent('Ele clicou no primeiro resultado') is None
    assert direct_relation_intent('Clique no primeiro resultado e envie dados') is None
    assert direct_relation_intent('Clique no primeiro ou segundo resultado') is None

def test_explicit_ordinal_routes_to_cursor_not_navigation(monkeypatch):
    import browser_link_grounding as links
    b=make_bridge();b._embedded_browser=Mock(active=TAB)
    b._embedded_browser.call.return_value={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':TAB,
        'status':'LOADED','url':'https://example.org/','generation':1}
    b._budgeted_conversation=Mock(side_effect=AssertionError('simple relation requires no model'))
    b._contextual_site_navigation=Mock(side_effect=AssertionError('must use cursor'))
    resolve=links.resolve_visible_link
    monkeypatch.setattr(links,'resolve_visible_link',lambda *a,**kw:resolve(*a,**kw,operation=Mock(return_value=observed_links())))
    click=Mock(return_value={'status':'BROWSER_REQUESTED','dispatched':False,'reply':'gesture'})
    monkeypatch.setattr(links,'click_observed_link',click)
    r=b._situated_web_request('Clique no primeiro resultado de pesquisa.')
    assert r['status']=='BROWSER_REQUESTED' and r['browser_link']['label']=='First'
    b._budgeted_conversation.assert_not_called()
    b._contextual_site_navigation.assert_not_called()
    click.assert_called_once()

def test_cursor_path_and_event_use_grounded_href(monkeypatch):
    from browser_link_grounding import click_observed_link,select_link
    import execution_authority
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda _:None)
    ctx={'kind':'NATIVE_TAB','tab_id':TAB,'url':'https://example.org/','generation':1,'status':'LOADED'}
    probe=observed_links()
    probe['links'][0]['url']='https://first.example.org/app?source=example#chat'
    target=select_link(probe,1)
    host=Mock()
    host.call.side_effect=[{'ok':True,'request_id':'move'},
        {'ok':True,'status':'PATH_OBSERVED','trajectory':[[155,120]]},
        {'ok':True,'request_id':'click'},{'ok':True,'status':'EVENT_DISPATCHED'},
        {'ok':True,'tab_id':TAB,'generation':1,'status':'LOADED','url':ctx['url']}]
    op=Mock(return_value={'ok':True,'url':ctx['url'],'width':800,'height':600})
    r=click_observed_link(host,ctx,target,operation=op)
    assert r['status']=='BROWSER_REQUESTED'
    assert host.call.call_args_list[2].args[2]['expected_link']==target['href']
    assert host.call.call_args_list[2].args[2]['gesture']=='click_esquerdo'


def test_sponsored_explicit_ordinal_reports_reason_without_acting():
    from browser_link_grounding import click_observed_link,select_link
    probe=observed_links();probe['links'][0]['sponsored']=True
    host=Mock();op=Mock()
    result=click_observed_link(host,{},select_link(probe,1),operation=op)
    assert result['link_rejection']=='sponsored'
    host.call.assert_not_called();op.assert_not_called()
