from unittest.mock import Mock
import pytest
from browser_goal_planner import (WebGoal, identify_goal, choose_method,
                                  BrowserGoalTracker, same_destination)
from test_v97r22_production import make_bridge


@pytest.mark.parametrize('command,url',[
    ('abra o google','https://www.google.com/'),
    ('acesse a Wikipédia','https://pt.wikipedia.org/'),
    ('abra www.ibge.gov.br','https://www.ibge.gov.br/'),
    ('abra https://example.org/','https://example.org/')])
def test_missing_tab_is_resolved_in_one_shell_request(command,url):
    b=make_bridge();b._window=object()
    b._budgeted_conversation=Mock(side_effect=AssertionError('no model needed for grounded goal'))
    result=b._send_command_impl(command)
    assert result['status']=='TAB_REQUESTED'
    assert result['browser_tab']=={'url':url}
    assert result['browser_goal']['method']=='CREATE_TAB_AND_NAVIGATE'
    assert result['browser_goal']['goal_verified'] is False
    assert b._browser_goal_tracker.summary()['status']=='PENDING'
    b._budgeted_conversation.assert_not_called()


def test_explicit_unknown_site_is_search_intermediate_not_success():
    b=make_bridge();b._window=object()
    result=b._send_command_impl('acesse o site do IPEA')
    assert result['status']=='TAB_REQUESTED'
    assert result['browser_tab']['url']=='https://www.google.com/search?q=IPEA'
    assert result['browser_goal']['goal']=='discover'
    assert not result['browser_goal']['goal_verified']


@pytest.mark.parametrize('command',['abra o Paint','como abrir o google?','não abra o google',
                                    'abra o google e envie dados','abra o site do token'])
def test_no_unrequested_web_resolution(command):
    assert identify_goal(command) is None


def test_native_context_mismatch_is_not_an_excuse_to_open_another_tab():
    shell={'tab_id':'web-'+'a'*32,'local_start':False}
    native={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':'web-'+'b'*32,'status':'LOADED',
            'url':'https://example.org/'}
    assert choose_method(WebGoal('https://example.org/'),shell=shell,native=native,
                         shell_available=True)=='REOBSERVE'


def test_transport_failure_does_not_mean_missing_tab():
    assert choose_method(WebGoal('https://example.org/'),shell=None,native={'ok':False},
                         shell_available=True)=='CAPABILITY_UNCONFIRMED'


def test_loaded_current_target_uses_no_duplicate_navigation():
    b=make_bridge();b._embedded_browser=Mock()
    b._embedded_browser.call.return_value={'ok':True,'scope':'INTERNAL_BROWSER',
        'status':'LOADED','tab_id':'web-'+'a'*32,'url':'https://www.google.com','generation':4}
    result=b._send_command_impl('abra o google')
    assert result['status']=='OBSERVED'
    assert result['browser_goal']['goal_verified']
    b._embedded_browser.call.assert_called_once_with('active_context')


def test_explicit_external_scope_is_not_overridden():
    b=make_bridge();b._window=object();b._browser_scope_hint='EXTERNAL_REQUESTED'
    result=b._send_command_impl('abra o google')
    assert result['status']=='TARGET_REQUIRED'
    assert 'browser_tab' not in result


def test_new_tab_observation_requires_binding_and_loaded_destination():
    t=BrowserGoalTracker();url='https://example.org/'
    t.request(WebGoal(url),'CREATE_TAB_AND_NAVIGATE')
    state={'ok':True,'visible':True,'status':'LOADED','url':url,'generation':1}
    assert t.observe('status','unbound',state) is None
    assert t.observe('show','wrong',state,requested_url='https://other.org/') is None
    assert t.observe('show','right',{**state,'status':'INITIALIZING'},requested_url=url) is None
    assert t.observe('status','wrong',state) is None
    assert t.observe('status','right',state)['goal_verified']
    assert t.summary()['content_verified'] is False


def test_active_navigation_requires_new_generation_and_exact_url():
    t=BrowserGoalTracker();url='https://example.org/'
    t.request(WebGoal(url),'NAVIGATE_ACTIVE',tab_id='a',previous_generation=5)
    state={'ok':True,'visible':True,'status':'LOADED','url':url,'generation':5}
    assert t.observe('status','a',state) is None
    r=t.observe('status','a',{**state,'generation':6,'url':'https://other.org/'})
    assert r['status']=='DESTINATION_UNCONFIRMED' and not r['goal_verified']


def test_discovery_does_not_claim_target_verified():
    t=BrowserGoalTracker()
    goal=identify_goal('abra o site da Embrapa')
    t.request(goal,'INITIAL_TAB',tab_id='a')
    state={'ok':True,'visible':True,'status':'LOADED','url':goal.url,'generation':2}
    result=t.observe('status','a',state)
    assert result['status']=='SEARCH_LOADED' and not result['goal_verified']


def test_receipt_expires():
    now=[0]
    t=BrowserGoalTracker(clock=lambda:now[0]);t.request(WebGoal('https://example.org/'),'CREATE_TAB_AND_NAVIGATE')
    now[0]=46
    assert t.summary()['status']=='VERIFICATION_EXPIRED'


def test_internal_delegation_routes_to_service_discovery_without_sending():
    bridge=make_bridge()
    bridge._browser_scope_hint='EXTERNAL_REQUESTED'
    bridge._contextual_site_navigation=Mock(return_value={'status':'BROWSER_REQUESTED'})
    result=bridge._send_command_impl('No navegador interno, peça ao ChatGPT para explicar um compilador.')
    goal=bridge._contextual_site_navigation.call_args.kwargs['goal']
    assert goal.target_label=='ChatGPT' and goal.kind=='discover'
    assert bridge._contextual_site_navigation.call_args.kwargs['complete_discovery']
    assert bridge._browser_scope_hint is None
    assert result['delegation']['request_sent'] is False


def test_service_request_never_uses_external_scope_or_private_service_name():
    from browser_goal_planner import identify_service_request
    assert identify_service_request('No navegador externo, peça ao ChatGPT para fazer uma calculadora.') is None
    assert identify_service_request('No navegador interno, peça ao meu serviço para fazer uma calculadora.') is None
