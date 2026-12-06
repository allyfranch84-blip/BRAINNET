"""Tracker-to-resume identity regressions, with effects simulated."""
import threading
import time
from types import SimpleNamespace as NS
from unittest.mock import Mock
import pytest
from browser_goal_planner import BrowserGoalTracker, WebGoal
from browser_task_plan import resume
from execution_authority import authorization_scope

URL='https://www.google.com/search?q=fixture'


def fixture():
    tracker=BrowserGoalTracker()
    tracker.request(WebGoal(URL,'search'),'NAVIGATE_ACTIVE',tab_id='a',previous_generation=1)
    state={'ok':True,'visible':True,'status':'LOADED','url':URL,'generation':2}
    assert tracker.observe('status','a',state)['status']=='DESTINATION_LOADED'
    context={'kind':'NATIVE_TAB','status':'LOADED','tab_id':'a','url':URL,'generation':2}
    plan={'steps':[{'op':'search','value':'fixture'},{'op':'write','value':'fixture'}],
          'frames':[NS(operation='search',postconditions=('search_loaded',)),
                    NS(operation='write',postconditions=('draft_readback_verified',))],
          'recipient':'','index':0,'chat':'chat','expires':time.monotonic()+60,
          'phase':'NAVIGATION','context':None,'receipts':[],
          'sequence':None,'tracker':tracker,'nav_count':1,'search_url':URL}
    result={'status':'EFFECT_VERIFIED','composition_receipt':{'insert_requested':True,'exact':True,
                    'focused':True,'submit_requested':False}}
    bridge=NS(_active_workspace_chat='chat',_browser_task_plan=plan,
              _browser_goal_sequence=None,_browser_goal_tracker=tracker,
              _situated_web_request=Mock(return_value=result))
    return bridge,context,NS(check_active=Mock())


@pytest.mark.parametrize('change',[{'tab_id':'b'},{'generation':3},
                                   {'url':URL+'&x=1'},{'generation':True}])
def test_receipt_cannot_be_reused_in_changed_document(change):
    bridge,context,budget=fixture()
    with authorization_scope(threading.Event()):
        result=resume(bridge,{**context,**change},budget)
    assert result['status']=='TARGET_CHANGED'
    bridge._situated_web_request.assert_not_called()


def test_exact_document_allows_authorized_continuation():
    bridge,context,budget=fixture()
    with authorization_scope(threading.Event()):
        result=resume(bridge,context,budget)
    assert result['status']=='PLAN_COMPLETED'
    assert not result['goal_verified']
    bridge._situated_web_request.assert_called_once()


def test_exact_document_does_not_grant_authority():
    bridge,context,budget=fixture()
    with pytest.raises(PermissionError):
        resume(bridge,context,budget)
    bridge._situated_web_request.assert_not_called()


@pytest.mark.parametrize('generation',[None,True,-1])
def test_tracker_requires_valid_generation_even_on_initial_load(generation):
    tracker=BrowserGoalTracker()
    tracker.request(WebGoal(URL,'search'),'INITIAL_TAB',tab_id='a')
    assert tracker.observe('status','a',{'ok':True,'visible':True,'status':'LOADED',
                           'url':URL,'generation':generation}) is None
    assert tracker.summary()['status']=='PENDING'
