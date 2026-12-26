import json
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from BRAINNET import _shell_browser_for_command
from execution_authority import command_authority
from situated_web_intent import parse_intent,resolve_web_goal,candidate_domain,intent_prompt
from test_v97r22_production import make_bridge

TAB='web-'+'a'*32
def model(action,target='',domain='',engine=''):
    return SimpleNamespace(text=json.dumps(dict(action=action,target=target,domain=domain,engine=engine)),finish_reason='stop')

@pytest.mark.parametrize('verb',['entre no','bote no','coloque no','adentre o'])
@pytest.mark.parametrize('target,domain',[('youtube','youtube.com'),('chat gpt','chatgpt.com')])
def test_contextual_utterances_use_selected_tab_without_verb_patterns(verb,target,domain):
    b=make_bridge()
    b._chat_history=[{'role':'user','text':'abra o navegador'},{'role':'ai','text':'Nova aba solicitada','resultStatus':'TAB_REQUESTED'}]
    b._budgeted_conversation=Mock(return_value=model('navigate',target,domain))
    b._contextual_site_navigation=Mock(wraps=b._contextual_site_navigation)
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':True})
    try:r=command_authority(b._send_command_impl)(verb+' '+target)
    finally:_shell_browser_for_command.reset(token)
    assert r['situated_intent']['source']=='SEMANTIC_MODEL'
    assert r['situated_intent']['surface']=='INITIAL_TAB'
    assert b._contextual_site_navigation.call_count==1
    if target=='chat gpt':
        # P63 disallows automatic discovery from a model-suggested host.
        goal=b._contextual_site_navigation.call_args.kwargs['goal']
        assert goal.kind=='candidate' and goal.url=='https://chatgpt.com/'
        assert r['status']=='TARGET_REQUIRED' and r['code']=='ASYNC_AUTHORITY_REQUIRED'
        assert not r['dispatched'] and not r['goal_verified']
        assert 'browser_navigation' not in r and 'browser_tab' not in r
    else:
        assert r['status']=='BROWSER_REQUESTED'
        assert r['browser_navigation']=={'tab_id':TAB,'url':'https://www.youtube.com/','expected_local_start':True}
        assert r['browser_goal']['goal']=='open' and not r['browser_goal']['goal_verified']
    prompt=b._budgeted_conversation.call_args.args[0]
    assert 'abra o navegador' in prompt and 'INITIAL_TAB' in prompt
    assert b._budgeted_conversation.call_args.kwargs['structured_intent'] is True

def test_unknown_name_uses_discovery_not_guessed_address():
    intent=parse_intent(model('navigate','Instituto Aurora','').text,'bote no Instituto Aurora')
    goal=resolve_web_goal(intent)
    assert goal.kind=='discover' and 'Instituto+Aurora' in goal.url
    assert candidate_domain('Chat GPT','chatgpt.com.evil.org') is None
    assert candidate_domain('Chat GPT','unrelated.com') is None
    assert candidate_domain('Chat GPT','chatgpt.com/login') is None

def test_target_must_be_grounded_in_current_user_turn():
    assert parse_intent(model('navigate','banco','banco.com').text,'entre no chat gpt') is None
    assert parse_intent(model('conversation','chatgpt').text,'como funciona chatgpt?') is None
    assert parse_intent('{"action":"eval"}','entre no chat gpt') is None

@pytest.mark.parametrize('command,action',[('como entrar no chat gpt?','conversation'),('não entre no chat gpt','no_action'),('entre no chat gpt e envie uma mensagem','other_action')])
def test_non_navigation_model_classification_does_not_dispatch(command,action):
    b=make_bridge();b._budgeted_conversation=Mock(return_value=model(action))
    b._contextual_site_navigation=Mock(side_effect=AssertionError('no navigation'))
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':True})
    try:r=b._situated_web_request(command)
    finally:_shell_browser_for_command.reset(token)
    assert r.get('route')=='CONVERSATION' if action=='conversation' else r['dispatched'] is False
    b._contextual_site_navigation.assert_not_called()

def test_changed_tab_or_generation_is_not_used_after_inference():
    b=make_bridge();b._embedded_browser=Mock(active=TAB)
    ctx={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':TAB,'status':'LOADED','url':'https://example.com/','generation':1}
    b._embedded_browser.call.side_effect=[ctx,{**ctx,'generation':2}]
    # A known site reaches tab revalidation without requesting a continuation.
    b._budgeted_conversation=Mock(return_value=model('navigate','youtube','youtube.com'))
    r=command_authority(b._send_command_impl)('entre no youtube')
    assert r['status']=='TARGET_CHANGED'
    assert b._embedded_browser.call.call_count==2

def test_candidate_load_is_not_official_identity_verification():
    from browser_goal_planner import BrowserGoalTracker
    goal=resolve_web_goal(parse_intent(model('navigate','chat gpt','chatgpt.com').text,'entre no chat gpt'))
    tracker=BrowserGoalTracker();tracker.request(goal,'INITIAL_TAB',tab_id=TAB)
    state={'ok':True,'visible':True,'status':'LOADED','url':goal.url}
    assert tracker.observe('status',TAB,state) is None
    receipt=tracker.observe('status',TAB,{**state,'generation':1})
    assert receipt['status']=='CANDIDATE_LOADED' and not receipt['goal_verified']


def test_desktop_intent_is_not_converted_into_browser_navigation():
    b=make_bridge();b._budgeted_conversation=Mock(return_value=model('desktop_action'))
    b._contextual_site_navigation=Mock(side_effect=AssertionError('not a browser goal'))
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':True})
    try:r=b._situated_web_request('abra o Paint no Windows')
    finally:_shell_browser_for_command.reset(token)
    assert r=={'route':'OTHER_ACTION'}
    b._contextual_site_navigation.assert_not_called()


def test_unknown_semantic_destination_cannot_start_unsupervised_discovery():
    b=make_bridge();b._budgeted_conversation=Mock(return_value=model('navigate','Instituto Aurora'))
    b._contextual_site_navigation=Mock(wraps=b._contextual_site_navigation)
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':True})
    try:r=command_authority(b._send_command_impl)('bote no Instituto Aurora')
    finally:_shell_browser_for_command.reset(token)
    proposal=b._contextual_site_navigation.call_args.kwargs
    assert proposal['semantic_context']['tab_id']==TAB
    assert proposal['goal'].kind=='discover' and 'Instituto+Aurora' in proposal['goal'].url
    assert r['code']=='ASYNC_AUTHORITY_REQUIRED' and not r['goal_verified']
    assert not r['dispatched'] and 'browser_navigation' not in r and 'browser_tab' not in r


@pytest.mark.parametrize('name,domain,kind',[('Instituto Aurora','','discover'),('chat gpt','chatgpt.com','candidate')])
def test_supervised_single_step_in_existing_tab_does_not_continue(name,domain,kind):
    # Exercise the existing single-step adapter separately from automatic discovery.
    b=make_bridge()
    goal=resolve_web_goal(parse_intent(model('navigate',name,domain).text,'entre no '+name))
    token=_shell_browser_for_command.set({'tab_id':TAB,'local_start':True})
    try:
        r=command_authority(b._contextual_site_navigation)(goal.url,goal=goal,complete_discovery=False,
            semantic_context={'kind':'INITIAL_TAB','tab_id':TAB})
    finally:_shell_browser_for_command.reset(token)
    assert r['status']=='BROWSER_REQUESTED'
    assert r['browser_navigation']=={'tab_id':TAB,'url':goal.url,'expected_local_start':True}
    assert r['browser_goal']['goal']==kind and not r['browser_goal']['goal_verified']
    assert getattr(b,'_browser_goal_sequence',None) is None


def test_independent_question_does_not_need_browser_classifier():
    from conversation_policy import independent_question
    from browser_context_read import visible_read_intent
    assert independent_question('Como faz macarrão?')
    assert independent_question('O que é neuroplasticidade?')
    assert not independent_question('Qual é o primeiro resultado de pesquisa?')
    assert not independent_question('Qual o motivo da falha anterior?')
    assert not independent_question('O que está no navegador?')
    assert visible_read_intent('O que está no navegador?')
    assert not independent_question('Clique no primeiro resultado')
