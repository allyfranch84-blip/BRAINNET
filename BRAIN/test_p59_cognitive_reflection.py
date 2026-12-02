from unittest.mock import Mock
import pytest
from internal_browser import contextual_search_intent
from browser_discovery import generic_browser_request,discover_browsers
from cognitive_reflection import ReflectionJournal,reflection_prompt

@pytest.mark.parametrize('text',[
    'no google pesquise como funciona um armario',
    'pesquise no google como funciona um armario',
    'pesquise como funciona um armario no google'])
def test_query_excludes_engine_phrase(text):
    assert contextual_search_intent(text)==('google','como funciona um armario')

def test_discovery_only_resolved_browser_images():
    inventory={'chrome':{'tipo':'PATH','cmd':'C:/Chrome/chrome.exe'},
               'brave':{'tipo':'PATH','cmd':'C:/Brave/brave.exe'},
               'opera helper':{'tipo':'PATH','cmd':'C:/Helper/cmd.exe'}}
    result=discover_browsers(inventory,resolve=lambda e:(e['cmd'],None),default='Brave')
    assert {c['label'] for c in result['candidates']}=={'Chrome','Brave'}
    assert result['default']=='Brave'
    assert generic_browser_request('abra o navegador externo')
    assert not generic_browser_request('como abrir o navegador externo?')

def test_journal_never_grants_authority_or_stores_text():
    journal=ReflectionJournal()
    assert journal.record({'status':'EFFECT_VERIFIED'}) is None
    for _ in range(70):
        journal.record({'status':'ACTION_BLOCKED','code':'OPEN_APP_NOT_GROUNDED','reply':'private content'})
    rows=journal.recent(64)
    assert len(rows)==64
    assert not rows[0]['execution_authorized'] and not rows[0]['goal_verified']
    assert 'private content' not in reflection_prompt(rows)
    assert 'OPEN_APP_NOT_GROUNDED' in reflection_prompt(rows)


def test_local_metadata_survives_restart_without_raw_reply(tmp_path):
    path=tmp_path/'failures.sqlite3'
    journal=ReflectionJournal(path)
    row=journal.record({'status':'ACTION_BLOCKED','code':'OPEN_APP_NOT_GROUNDED','reply':'private content'},'task1')
    assert journal.persistence=='LOCAL_METADATA'
    reopened=ReflectionJournal(path)
    assert reopened.recent()[0]['id']==row['id']
    assert b'private content' not in path.read_bytes()


def test_motor_open_failure_keeps_structured_code(monkeypatch):
    from test_v97r22_production import make_bridge
    import ui_motor_context
    b=make_bridge();budget=Mock(deadline_monotonic=10**12)
    opening=Mock(return_value={'status':'ACTION_BLOCKED','code':'APP_NOT_ENUMERATED','dispatched':False})
    monkeypatch.setattr(ui_motor_context,'open_application',opening)
    result=b._execute_motor_plan({'steps':[{'action':'open_app','target':'google'}]},budget,{},None,None,None,'SEMANTIC_MODEL','modelo',key='abra o google')
    assert result['code']=='APP_NOT_ENUMERATED' and not result['dispatched']

def test_review_uses_intent_and_observations_then_grounded_alternative(monkeypatch):
    from types import SimpleNamespace
    from test_v97r22_production import make_bridge
    from BRAINNET import _shell_browser_for_command
    import causal_trajectory
    import threading,time
    b=make_bridge()
    monkeypatch.setattr(causal_trajectory,'DynamicAppInventory',lambda:Mock(refresh_inventory=Mock(return_value={'chrome':{},'edge':{}})))
    b._reflection_journal=ReflectionJournal()
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text='{"next_step":"navigate_original_site","reason":"A aba interna é o alvo."}',finish_reason='stop'))
    budget=Mock(task_id='test',cancellation_event=threading.Event(),deadline_monotonic=time.monotonic()+60)
    token=_shell_browser_for_command.set({'tab_id':'web-'+'a'*32,'local_start':True})
    try:r=b._review_action_failure('abra o google',{'status':'ACTION_BLOCKED','code':'APP_NOT_ENUMERATED','reply':'falha','logs':[],'dispatched':False},budget)
    finally:_shell_browser_for_command.reset(token)
    assert r['status']=='BROWSER_REQUESTED' and r['browser_navigation']['url']=='https://www.google.com/'
    assert r['action_review']['status']=='ALTERNATIVE_REQUESTED'
    assert b._reflection_journal.recent()[0]['code']=='APP_NOT_ENUMERATED'
    prompt=b._budgeted_conversation.call_args.args[0]
    assert 'abra o google' in prompt and 'shell_local_start' in prompt and 'app_inventory' in prompt

def test_review_does_not_retry_dispatched_or_unknown_action(monkeypatch):
    from types import SimpleNamespace
    from test_v97r22_production import make_bridge
    import causal_trajectory
    import threading,time
    b=make_bridge()
    monkeypatch.setattr(causal_trajectory,'DynamicAppInventory',lambda:Mock(refresh_inventory=Mock(return_value={})))
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(text='{"next_step":"navigate_original_site","reason":"inventado"}',finish_reason='stop'))
    b._contextual_site_navigation=Mock(side_effect=AssertionError('no ungrounded retry'))
    budget=Mock(task_id='test',cancellation_event=threading.Event(),deadline_monotonic=time.monotonic()+60)
    r=b._review_action_failure('abra aplicativo desconhecido',{'status':'ACTION_BLOCKED','code':'APP_NOT_ENUMERATED','reply':'falha','logs':[],'dispatched':True},budget)
    assert r['status']=='ACTION_BLOCKED' and r['action_review']['status']=='PLANNER_UNAVAILABLE'
    b._contextual_site_navigation.assert_not_called()

def test_review_parser_rejects_unavailable_method():
    from cognitive_reflection import parse_review
    with pytest.raises(ValueError):
        parse_review('{"next_step":"arbitrary_command","reason":"execute"}',[{'id':'clarify_target'}])
