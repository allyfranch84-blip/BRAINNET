"""Browser scope uses the existing CognitiveContext goal slot."""
from unittest.mock import Mock
from cognitive_context import CognitiveContext
from test_moac_chat_vehicle import setup_bridge, isolated_chat_storage

def test_pending_browser_scope_reuses_literal_query(monkeypatch):
    b=setup_bridge(monkeypatch)
    b._cognitive_context=CognitiveContext(None)
    b.get_browser_preference=Mock(return_value={'mode':'ask'})
    b._contextual_site_navigation=Mock(return_value={'status':'BROWSER_REQUESTED','reply':'Solicitado','logs':[]})
    b._budgeted_conversation=Mock(side_effect=AssertionError('scope requires no LLM'))
    r=b.send_command('no google pesquise energia solar')
    assert r['status']=='BROWSER_CHOICE_REQUIRED'
    assert r['workspace_goal']['missing']==['scope']
    b._contextual_site_navigation.assert_not_called()
    r=b.send_command('interno')
    assert r['status']=='BROWSER_REQUESTED'
    assert r['browser_search_goal']['query']=='energia solar'
    b._contextual_site_navigation.assert_called_once()
    assert b._cognitive_context.goal_focus('v2-chat') is None

def test_pending_browser_scope_is_not_an_automatic_effect(monkeypatch):
    b=setup_bridge(monkeypatch)
    b._cognitive_context=CognitiveContext(None)
    b.get_browser_preference=Mock(return_value={'mode':'ask'})
    b._contextual_site_navigation=Mock(side_effect=AssertionError('no navigation'))
    b.send_command('no google pesquise óptica')
    assert b.send_command('oi')['status']=='CONVERSATION'
    assert b._cognitive_context.goal_focus('v2-chat') is None
    b._contextual_site_navigation.assert_not_called()
