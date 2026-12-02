from unittest.mock import Mock
from browser_goal_sequence import BrowserGoalSequence,matching_result
from browser_goal_planner import WebGoal
from internal_browser import search_url

GOAL=WebGoal(search_url('google','Example Service'),'discover','Example Service')
DEST='https://exampleservice.example.org/'
STATE={'ok':True,'visible':True,'status':'LOADED','url':GOAL.url,'generation':1}
CONTEXT={**STATE,'scope':'INTERNAL_BROWSER','tab_id':'tab'}
PROBE={'ok':True,'status':'OBSERVED','scroll':[0,0],'links':[
    {'label':'Example Service','url':DEST,'box':[0,10,100,50]}]}

def test_plan_waits_for_matching_tab_then_opens_and_observes():
    s=BrowserGoalSequence(GOAL)
    host=Mock();host.call.side_effect=[CONTEXT,{'ok':True}]
    op=Mock(return_value=PROBE)
    assert s.observe('status','tab',STATE,host,operation=op) is None
    assert s.observe('show','tab',STATE,host,requested_url='https://other.org/',operation=op) is None
    r=s.observe('show','tab',STATE,host,requested_url=GOAL.url,operation=op)
    assert r['stage']=='WAIT_DESTINATION' and op.call_count==2
    host.call.assert_called_with('navigate','tab',{'url':DEST,'expected_url':GOAL.url,'expected_generation':1})
    r=s.observe('status','tab',{**STATE,'url':DEST,'generation':2},host,operation=op)
    assert r['stage']=='CANDIDATE_LOADED' and not r['goal_verified']
    assert op.call_count==2

def test_cancelled_sequence_never_dispatches():
    s=BrowserGoalSequence(GOAL,tab_id='tab');s.cancel()
    host=Mock()
    assert s.observe('status','tab',STATE,host)['stage']=='CANCELLED'
    host.call.assert_not_called()

def test_matching_result_does_not_choose_first_unrelated_link():
    assert matching_result({**PROBE,'links':[{'label':'Unrelated','url':'https://unrelated.org/'},*PROBE['links']]},GOAL.target_label)['url']==DEST
    assert matching_result({**PROBE,'links':[*PROBE['links'],{'label':'Example Service','url':'https://exampleservice.other.org/'}]},GOAL.target_label) is None
    assert matching_result({**PROBE,'links':[{'label':'Example Service','url':'https://other.org/'}]},GOAL.target_label) is None

def test_changed_results_do_not_navigate():
    s=BrowserGoalSequence(GOAL,tab_id='tab');host=Mock();host.call.return_value=CONTEXT
    op=Mock(side_effect=[PROBE,{**PROBE,'scroll':[0,10]}])
    assert s.observe('status','tab',STATE,host,operation=op)['stage']=='CONTEXT_CHANGED'
    host.call.assert_called_once_with('active_context')

def test_expired_sequence_does_not_probe():
    now=[0];s=BrowserGoalSequence(GOAL,tab_id='tab',clock=lambda:now[0]);now[0]=46
    host=Mock()
    assert s.observe('status','tab',STATE,host)['stage']=='EXPIRED'
    host.call.assert_not_called()
