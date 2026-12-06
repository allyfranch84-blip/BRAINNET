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


def test_shared_deliberation_preserves_multiple_surfaces(monkeypatch):
    import json
    from types import SimpleNamespace
    from cognitive_context import deliberation_context
    from browser_task_plan import propose
    from situated_desktop_intent import prompt_goal
    import moac_taught_relations
    lesson = ({"subject":"chat","predicate":"enables","object":"uma conversa",
               "origin":"TAUGHT_PROPOSAL","facts_verified":False},)
    monkeypatch.setattr(moac_taught_relations, 'reviewed_planning_relations',
                        lambda request, check: lesson)
    snapshot={'channels':{'windows':{'status':'OBSERVED','age_ms':50},
                          'spatial':{'status':'OBSERVED'}},
              'foreground':11,
              'windows':[{'app':'mspaint.exe','hwnd':11,'pid':1,'started':1.0,
                          'minimized':False,'title':'PRIVATE_TITLE'},
                         {'app':'notepad.exe','hwnd':12,'pid':2,'started':2.0,'minimized':False}]}
    browser={'kind':'NATIVE_TAB','status':'LOADED','tab_id':'tab','generation':1,
             'url':'https://example.org/private/path?token=PRIVATE_TOKEN'}
    b=SimpleNamespace(_kernel=SimpleNamespace(perceptual_present=SimpleNamespace(snapshot=lambda:snapshot)),
                      get_browser_preference=lambda:{'mode':'internal'})
    shared=deliberation_context(b,'use o chat e o Paint',browser)
    assert shared['desktop']['windows']==[{'app':'mspaint','foreground':True,'minimized':False},
                                           {'app':'notepad','foreground':False,'minimized':False}]
    assert shared['internal_browser']['host']=='example.org'
    assert shared['internal_browser']['preference']=='internal'
    assert shared['concept_candidates']==lesson and not shared['action_authorized']
    assert 'PRIVATE_' not in json.dumps(shared)
    b._budgeted_conversation=Mock(return_value=SimpleNamespace(
        text=json.dumps({'route':'other','recipient':'','steps':[]}),finish_reason='stop'))
    budget=SimpleNamespace(check_active=lambda:None)
    assert propose(b,'use o chat e o Paint',budget,browser) is None
    data=json.loads(b._budgeted_conversation.call_args.args[0].split('Estado e solicitação: ',1)[1])
    assert data['state']['shared_context']['desktop']==shared['desktop']
    assert data['state']['shared_context']['concept_candidates']==list(lesson)
    desktop=json.loads(prompt_goal('use o chat e o Paint',{}, {}, [], True,
                        shared_context=shared).rsplit('Dados: ',1)[1])
    assert desktop['shared_context']['internal_browser']==shared['internal_browser']
    snapshot['channels']['windows']['status']='STALE'
    assert deliberation_context(b,'chat',browser)['desktop']['windows']==[]
    unconfirmed=deliberation_context(b,'chat',{**browser,'status':'LOADING'})
    assert unconfirmed['internal_browser']['host']==''
