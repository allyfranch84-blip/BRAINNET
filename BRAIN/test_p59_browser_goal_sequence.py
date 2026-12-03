from unittest.mock import Mock
from concurrent.futures import Future
from browser_goal_sequence import BrowserGoalSequence,observed_candidates,parse_selection,selection_prompt
from browser_goal_planner import WebGoal
from internal_browser import search_url

GOAL=WebGoal(search_url('google','Example Service'),'discover','Example Service')
DEST='https://exampleservice.example.org/'
STATE={'ok':True,'visible':True,'status':'LOADED','url':GOAL.url,'generation':1}
CONTEXT={**STATE,'scope':'INTERNAL_BROWSER','tab_id':'tab'}
PROBE={'ok':True,'status':'OBSERVED','scroll':[0,0],'links':[
    {'label':'Example Service','url':DEST,'box':[0,10,100,50]}]}

def immediate(function):
    future=Future();future.set_result(function());return future

def sequence(**kwargs):
    return BrowserGoalSequence(GOAL,infer=lambda *_:'{"id":1,"role":"service_entry","evidence":"Example Service"}',launch=immediate,**kwargs)

def test_plan_waits_for_matching_tab_then_opens_and_observes():
    s=sequence()
    host=Mock()
    host.call.side_effect=[CONTEXT,CONTEXT,{'ok':True,'request_id':'move'},CONTEXT,
        {'ok':True,'status':'PATH_OBSERVED','trajectory':[[50,30]]},{'ok':True,'request_id':'click'}]
    viewport={'ok':True,'status':'OBSERVED','url':GOAL.url,'width':800,'height':600,'previous':None}
    op=Mock(side_effect=[PROBE,PROBE,viewport])
    assert s.observe('status','tab',STATE,host,operation=op) is None
    assert s.observe('show','tab',STATE,host,requested_url='https://other.org/',operation=op) is None
    r=s.observe('show','tab',STATE,host,requested_url=GOAL.url,operation=op)
    assert r['stage']=='EVALUATING' and op.call_count==1
    r=s.observe('status','tab',STATE,host,operation=op)
    assert r['stage']=='MOVING_CURSOR' and op.call_count==3
    assert host.call.call_args.args[0]=='pointer_job_start'
    assert host.call.call_args.args[2]['mode']=='pointer_path'
    r=s.observe('status','tab',STATE,host,operation=op)
    assert r['stage']=='WAIT_DESTINATION' and r['click_requested']
    args=host.call.call_args.args
    assert args[0]=='pointer_job_start' and args[2]['mode']=='pointer_event'
    assert args[2]['expected_link']==DEST and args[2]['gesture']=='click_esquerdo'
    assert not any(c.args[0]=='navigate' for c in host.call.call_args_list)
    r=s.observe('status','tab',{**STATE,'url':DEST,'generation':2},host,operation=op)
    assert r['stage']=='CANDIDATE_LOADED' and not r['goal_verified']
    assert op.call_count==3

def test_cancelled_sequence_never_dispatches():
    s=BrowserGoalSequence(GOAL,tab_id='tab');s.cancel()
    host=Mock()
    assert s.observe('status','tab',STATE,host)['stage']=='CANCELLED'
    host.call.assert_not_called()

def test_rebranded_service_is_eligible_without_literal_name_or_domain():
    probe={**PROBE,'links':[{'label':'News about Example Service','url':'https://news.example.org/'},
                            {'label':'New conversational workspace','url':'https://workspace.vendor.org/',
                             'context':'The former Example Service now lives here'}]}
    rows=observed_candidates(probe)
    assert len(rows)==2
    assert 'former Example Service' in selection_prompt(GOAL,rows)
    assert parse_selection('{"id":2,"role":"service_entry","evidence":"The former Example Service now lives here"}',rows)['url']=='https://workspace.vendor.org/'
    for raw in ('{"id":0}','{"id":3}','{"id":true}','{"url":"https://evil.org/"}','{"id":2,"url":"https://evil.org/"}'):
        assert parse_selection(raw,rows) is None

def test_changed_results_do_not_navigate():
    s=sequence(tab_id='tab');host=Mock();host.call.return_value=CONTEXT
    op=Mock(side_effect=[PROBE,{**PROBE,'scroll':[0,10]}])
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='EVALUATING'
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='CONTEXT_CHANGED'
    assert host.call.call_count==2
    assert all(c.args==('active_context',) for c in host.call.call_args_list)

def test_no_heading_candidates_triggers_other_observation():
    s=sequence(tab_id='tab');host=Mock();host.call.return_value=CONTEXT
    op=Mock(side_effect=[{**PROBE,'links':[]},PROBE])
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='WAIT_SEARCH'
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='EVALUATING'
    assert op.call_args.kwargs['data']=={'results_only':False}

def test_cancel_while_model_pending_prevents_navigation():
    pending=Future()
    s=BrowserGoalSequence(GOAL,tab_id='tab',infer=Mock(),launch=lambda _:pending)
    host=Mock();host.call.return_value=CONTEXT
    assert s.observe('status','tab',STATE,host,operation=Mock(return_value=PROBE))['stage']=='EVALUATING'
    s.cancel()
    assert s.observe('status','tab',STATE,host)['stage']=='CANCELLED'
    assert pending.cancelled()
    host.call.assert_called_once_with('active_context')

def test_model_abstention_does_not_navigate():
    s=BrowserGoalSequence(GOAL,tab_id='tab',infer=lambda *_:'{"id":0}',launch=immediate)
    host=Mock();host.call.return_value=CONTEXT
    op=Mock(return_value=PROBE)
    s.observe('status','tab',STATE,host,operation=op)
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='WAIT_SEARCH'
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='EVALUATING'
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='TARGET_UNCONFIRMED'
    assert all(c.args==('active_context',) for c in host.call.call_args_list)

def test_expired_sequence_does_not_probe():
    now=[0];s=BrowserGoalSequence(GOAL,tab_id='tab',clock=lambda:now[0]);now[0]=46
    host=Mock()
    assert s.observe('status','tab',STATE,host)['stage']=='EXPIRED'
    host.call.assert_not_called()


def test_search_parameters_do_not_change_goal_identity():
    from browser_goal_sequence import same_search
    assert same_search(GOAL.url+'&sourceid=chrome',GOAL.url)
    assert not same_search(GOAL.url+'&q=other',GOAL.url)
    assert not same_search('https://other.org/search?q=Example+Service',GOAL.url)

def test_explicit_destination_is_one_shell_request_with_continuation(monkeypatch):
    from BRAINNET import _shell_browser_for_command
    from adaptive_resource_controller import current_task_budget
    from test_v97r22_production import make_bridge
    import execution_authority
    b=make_bridge();b._window=object()
    b._budgeted_conversation=Mock(side_effect=AssertionError('no model required'))
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda *_:None)
    budget=current_task_budget.set(Mock())
    shell=_shell_browser_for_command.set({'tab_id':'web-'+'a'*32,'local_start':True})
    try:
        r=b._send_command_impl('abra o Example Service no navegador interno')
    finally:
        current_task_budget.reset(budget);_shell_browser_for_command.reset(shell)
    assert r['status']=='BROWSER_REQUESTED'
    assert r['browser_navigation']['url']==GOAL.url
    assert r['browser_goal']['sequence']=='DISCOVER_OBSERVE_OPEN_VERIFY'
    assert b._browser_goal_sequence.goal.target_label=='Example Service'
    b._budgeted_conversation.assert_not_called()


def test_transient_hide_preserves_same_tab_goal():
    s=sequence(tab_id='tab');host=Mock()
    assert s.observe('hide','tab',{'ok':True},host)['stage']=='WAIT_SEARCH'
    assert not s.cancelled.is_set()
    host.call.assert_not_called()
    host.call.return_value=CONTEXT
    assert s.observe('show','tab',STATE,host,operation=Mock(return_value=PROBE))['stage']=='EVALUATING'
    assert s.observe('close','tab',{'ok':True},host)['stage']=='CANCELLED'

def test_unconfirmed_motion_never_clicks():
    s=sequence(tab_id='tab');host=Mock()
    host.call.side_effect=[CONTEXT,CONTEXT,{'ok':True,'request_id':'move'},CONTEXT,
                           {'ok':False,'status':'MARKER_UNCONFIRMED'}]
    viewport={'ok':True,'status':'OBSERVED','url':GOAL.url,'width':800,'height':600}
    op=Mock(side_effect=[PROBE,PROBE,viewport])
    for _ in range(3):r=s.observe('status','tab',STATE,host,operation=op)
    assert r['stage']=='MOTOR_UNCONFIRMED' and not r['click_requested']
    assert sum(c.args[0]=='pointer_job_start' for c in host.call.call_args_list)==1


def test_same_origin_redirect_is_observed_without_official_identity():
    s=sequence(tab_id='tab')
    s.stage='WAIT_DESTINATION';s.generation=1;s.destination=DEST
    r=s.observe('status','tab',{**STATE,'generation':2,'url':DEST+'app?source=redirect'},Mock())
    assert r['stage']=='CANDIDATE_LOADED' and r['destination_observed']
    assert not r['goal_verified'] and not r['official_identity_verified']

def test_cross_origin_redirect_is_not_accepted():
    s=sequence(tab_id='tab')
    s.stage='WAIT_DESTINATION';s.generation=1;s.destination=DEST
    r=s.observe('status','tab',{**STATE,'generation':2,'url':'https://different.org/'},Mock())
    assert r['stage']=='DESTINATION_UNCONFIRMED'


def test_learned_route_revalidates_focal_candidate_without_model(tmp_path):
    from browser_composer_goal import ComposerAttention
    from browser_goal_sequence import observed_candidates
    mem=ComposerAttention(tmp_path/'schema.json')
    assert mem.learn_route(GOAL.target_label,GOAL.url,observed_candidates(PROBE)[0],
        {'width':800,'height':600},composer_verified=True,destination_observed=True)
    model=Mock(side_effect=AssertionError('unnecessary model'))
    s=BrowserGoalSequence(GOAL,tab_id='tab',infer=model,composer_memory=mem)
    host=Mock();host.call.side_effect=[CONTEXT,{'ok':True,'request_id':'move'}]
    viewport={'ok':True,'status':'OBSERVED','url':GOAL.url,'width':800,'height':600}
    op=Mock(side_effect=[PROBE,PROBE,viewport])
    r=s.observe('status','tab',STATE,host,operation=op)
    assert r['stage']=='MOVING_CURSOR' and r['route_attention']=='FOCAL_REVALIDATED'
    assert op.call_args_list[0].kwargs['data']['region']==op.call_args_list[1].kwargs['data']['region']
    model.assert_not_called()

def test_changed_learned_route_falls_back_to_semantic_search(tmp_path):
    from browser_composer_goal import ComposerAttention
    from browser_goal_sequence import observed_candidates
    mem=ComposerAttention(tmp_path/'schema.json')
    assert mem.learn_route(GOAL.target_label,GOAL.url,observed_candidates(PROBE)[0],
        {'width':800,'height':600},composer_verified=True,destination_observed=True)
    s=sequence(tab_id='tab',composer_memory=mem)
    host=Mock();host.call.return_value=CONTEXT
    op=Mock(side_effect=[{**PROBE,'links':[]},PROBE])
    r=s.observe('status','tab',STATE,host,operation=op)
    assert r['stage']=='EVALUATING' and r['route_attention']=='EXPLORATION'
    assert 'region' not in op.call_args.kwargs['data']


def test_competing_links_require_grounded_independent_agreement():
    from threading import Event
    from browser_goal_sequence import evaluate_candidates
    probe={**PROBE,'links':[
        {'label':'Example Service training','url':'https://training.vendor.org/','context':'Courses and support for businesses'},
        {'label':'New workspace','url':'https://workspace.vendor.org/','context':'Start a conversation with the former Example Service'}]}
    rows=observed_candidates(probe)
    good='{"id":2,"role":"service_entry","evidence":"Start a conversation with the former Example Service"}'
    bad='{"id":1,"role":"service_entry","evidence":"Courses and support for businesses"}'
    invented='{"id":2,"role":"service_entry","evidence":"Invented description"}'
    assert parse_selection(invented,rows) is None
    assert parse_selection('{"id":1,"role":"training","evidence":"Courses and support for businesses"}',rows) is None
    infer=Mock(side_effect=[good,bad])
    assert evaluate_candidates(infer,GOAL,rows,45,Event(),lambda:0) is None
    infer=Mock(side_effect=[good,good])
    assert evaluate_candidates(infer,GOAL,rows,45,Event(),lambda:0)==2
    assert 'Reavalie independentemente' in infer.call_args.args[0]

def test_cancel_reason_is_preserved_and_reported():
    s=sequence(tab_id='tab')
    s.cancel('STOP_EXECUTION')
    s.cancel('NEW_USER_COMMAND')
    assert s.summary()['cancel_reason']=='STOP_EXECUTION'
    assert 'STOP_EXECUTION' in s.summary()['detail']


def test_sponsored_or_search_origin_references_are_not_eligible():
    rows=[{'label':'Paid result','url':'https://paid.example.org/','sponsored':True},
          {'label':'Search reference','url':'https://www.google.com/click?id=123'},
          {'label':'New tab','url':'https://popup.example.org/','same_tab':False},
          {'label':'Usable entry','url':DEST,'box':[10,20,150,40],'point':[25,30]}]
    candidates=observed_candidates({**PROBE,'links':rows},source=GOAL.url)
    assert len(candidates)==2 and candidates[0]['new_tab'] and candidates[1]['point']==[25,30]

def test_no_eligible_link_can_explore_with_own_scroll():
    s=sequence(tab_id='tab')
    host=Mock()
    host.call.side_effect=[CONTEXT,CONTEXT,{'ok':True,'request_id':'move'},
        CONTEXT,{'ok':True,'status':'PATH_OBSERVED','trajectory':[[400,300]]},
        {'ok':True,'request_id':'scroll'},CONTEXT,{'ok':True,'status':'EVENT_DISPATCHED'},
        CONTEXT]
    empty={**PROBE,'links':[],'can_scroll_down':True}
    viewport={'ok':True,'status':'OBSERVED','url':GOAL.url,'width':800,'height':600}
    op=Mock(side_effect=[empty,empty,viewport,{**PROBE,'scroll':[0,480]}])
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='WAIT_SEARCH'
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='SCROLL_MOVE'
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='SCROLL_EVENT'
    assert host.call.call_args.args[2]['gesture']=='scroll_baixo'
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='WAIT_SEARCH'
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='EVALUATING'
    assert s.scroll_steps==1
    assert not s.click_requested


def test_popup_is_exact_current_click_only():
    from threading import Event
    from embedded_browser import popup_matches
    cancel=Event()
    pending={'href':DEST,'source':GOAL.url,'generation':1,'deadline':2,'cancel':cancel}
    kwargs={'active':True,'user_initiated':True,'clock':lambda:1}
    assert popup_matches(pending,DEST,GOAL.url,1,**kwargs)
    assert not popup_matches(pending,'https://different.org/',GOAL.url,1,**kwargs)
    assert not popup_matches(pending,DEST,GOAL.url,2,**kwargs)
    assert not popup_matches(pending,DEST,GOAL.url,1,**{**kwargs,'user_initiated':False})
    assert not popup_matches(pending,DEST,GOAL.url,1,**{**kwargs,'clock':lambda:3})
    cancel.set()
    assert not popup_matches(pending,DEST,GOAL.url,1,**kwargs)

def test_rejection_counts_distinguish_discovery_from_selection():
    rejected={}
    probe={**PROBE,'links':[{'label':'Ad','url':DEST,'sponsored':True},
        {'label':'Search reference','url':'https://www.google.com/click?id=1'},
        {'label':'Invalid','url':'javascript:void(0)'}]}
    assert observed_candidates(probe,rejections=rejected,source=GOAL.url)==[]
    assert rejected=={'sponsored':1,'search_origin_reference':1,'invalid_url':1}


def test_recovery_excludes_failed_candidate_without_fixed_brand():
    from types import SimpleNamespace
    from threading import Event
    s=sequence(tab_id='tab')
    s.target=observed_candidates(PROBE)[0];s.source_url=GOAL.url
    s.stage='COMPOSER';s.composer=SimpleNamespace(recovery_reason='NO_EXPECTED_AFFORDANCE',cancelled=Event())
    ctx={**CONTEXT,'url':DEST,'generation':2}
    host=Mock();host.call.return_value={'ok':True,'status':'LOADING'}
    result=s.recover_destination(ctx,host)
    assert result['stage']=='WAIT_RETURN' and result['recoveries']==1
    host.call.assert_called_once_with('navigate','tab',{'url':GOAL.url,'expected_url':DEST,'expected_generation':2})
    alternate={**PROBE,'links':[PROBE['links'][0],{'label':'New workspace','url':'https://workspace.vendor.org/'}]}
    assert [c['url'] for c in s.eligible_candidates(alternate)]==['https://workspace.vendor.org/']
    assert s.observe('status','tab',{**STATE,'generation':3},host)['stage']=='WAIT_SEARCH'
    assert not s.route_learned

def test_recovery_does_not_repeat_without_semantic_or_perceptual_evidence():
    from types import SimpleNamespace
    from threading import Event
    s=sequence(tab_id='tab')
    s.target=observed_candidates(PROBE)[0];s.source_url=GOAL.url
    s.stage='COMPOSER';s.composer=SimpleNamespace(recovery_reason=None,cancelled=Event(),
        summary=lambda:{'stage':'COMPOSER_UNCONFIRMED'})
    host=Mock()
    assert s.recover_destination({**CONTEXT,'url':DEST,'generation':2},host)['stage']=='COMPOSER_UNCONFIRMED'
    host.call.assert_not_called()


def test_direct_public_link_with_parameters_is_not_discarded():
    url='https://workspace.vendor.org/app?source=example#chat'
    rows=observed_candidates({**PROBE,'links':[{'label':'New workspace','url':url,'context':'Begin a conversation'}]},source=GOAL.url)
    assert len(rows)==1 and rows[0]['href']==url
    prompt=selection_prompt(GOAL,rows)
    assert 'https://workspace.vendor.org/app' in prompt and 'source=example' not in prompt
    assert parse_selection('{"id":1,"role":"service_entry","evidence":"https://workspace.vendor.org/app"}',rows)==rows[0]

def test_popup_parameters_must_match_exact_observed_link():
    from threading import Event
    from embedded_browser import popup_matches
    url=DEST+'app?source=example#chat'
    pending={'href':url,'source':GOAL.url,'generation':1,'deadline':2,'cancel':Event()}
    kw={'active':True,'user_initiated':True,'clock':lambda:1}
    assert popup_matches(pending,url,GOAL.url,1,**kw)
    assert not popup_matches(pending,url.replace('source=example','source=other'),GOAL.url,1,**kw)
    assert not popup_matches(pending,DEST+'app',GOAL.url,1,**kw)


def test_loaded_destination_waits_for_consistent_composer_context():
    s=sequence(tab_id='tab',prepare_composer=True)
    s.stage='WAIT_DESTINATION';s.destination=DEST;s.generation=1
    host=Mock()
    loaded={**STATE,'url':DEST,'generation':2}
    host.call.side_effect=[{'ok':True,'scope':'NONE'},{**loaded,'scope':'INTERNAL_BROWSER','tab_id':'tab'}]
    assert s.observe('status','tab',loaded,host)['stage']=='WAIT_COMPOSER_CONTEXT'
    assert s.observe('status','tab',loaded,host)['stage']=='OBSERVE_COMPOSER'
    assert s.composer.context['url']==DEST
    assert not s.route_learned


def test_direct_candidate_uses_same_composer_observation():
    goal=WebGoal(DEST,'candidate','Example Assistant')
    s=BrowserGoalSequence(goal,tab_id='tab',previous_generation=1,prepare_composer=True,infer=Mock())
    host=Mock()
    loaded={**STATE,'url':DEST+'app','generation':2}
    host.call.return_value={**loaded,'scope':'INTERNAL_BROWSER','tab_id':'tab'}
    assert s.observe('status','tab',{**STATE,'url':DEST},host)['stage']=='WAIT_DESTINATION'
    host.call.assert_not_called()
    r=s.observe('status','tab',loaded,host)
    assert r['stage']=='OBSERVE_COMPOSER' and r['destination_observed']
    assert not r['goal_verified'] and not r['route_learned']
    assert s.composer.target=='Example Assistant'

def test_direct_candidate_does_not_act_on_cross_domain_redirect():
    s=BrowserGoalSequence(WebGoal(DEST,'candidate','Example Assistant'),tab_id='tab',
        previous_generation=1,prepare_composer=True,infer=Mock())
    host=Mock()
    r=s.observe('status','tab',{**STATE,'url':'https://other.example.org/','generation':2},host)
    assert r['stage']=='DESTINATION_UNCONFIRMED'
    host.call.assert_not_called()

def test_named_candidate_shell_request_preserves_continuation(monkeypatch):
    from BRAINNET import _shell_browser_for_command
    from adaptive_resource_controller import current_task_budget
    from test_v97r22_production import make_bridge
    import execution_authority
    b=make_bridge();b._window=object()
    monkeypatch.setattr(execution_authority,'require_action_allowed',lambda *_:None)
    budget=current_task_budget.set(Mock())
    shell=_shell_browser_for_command.set({'tab_id':'web-'+'a'*32,'local_start':True})
    try:r=b._contextual_site_navigation(DEST,goal=WebGoal(DEST,'candidate','Example Assistant'),complete_discovery=True)
    finally:
        current_task_budget.reset(budget);_shell_browser_for_command.reset(shell)
    assert r['status']=='BROWSER_REQUESTED'
    assert r['browser_goal']['sequence']=='OBSERVE_DESTINATION_AND_COMPOSER'
    assert b._browser_goal_sequence.stage=='WAIT_DESTINATION'
