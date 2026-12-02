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
