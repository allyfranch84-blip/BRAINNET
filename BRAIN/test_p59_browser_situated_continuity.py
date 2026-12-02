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
