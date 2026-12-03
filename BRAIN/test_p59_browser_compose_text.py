import time
from threading import Event
from unittest.mock import Mock
from execution_authority import authorization_scope
from browser_composer_goal import write_text_to_focused_field
from situated_web_intent import explicit_composition

CTX={'kind':'NATIVE_TAB','url':'https://example.org/','tab_id':'tab','generation':1,'status':'LOADED'}
FIELD={'kind':'editable','role':'textbox','label':'Compose','placeholder':'Ask','box':[50,450,750,550]}
ACTIVE={'ok':True,'status':'OBSERVED','focused':True,'field':FIELD,'empty':True}
WRITTEN={'ok':True,'status':'OBSERVED','field_match':True,'written':True}
VERIFIED={'ok':True,'status':'OBSERVED','field_match':True,'focused':True,'exact':True}

def run(op,text='retorne a mensagem teste completo apenas 47489'):
    budget=Mock(deadline_monotonic=time.monotonic()+30,cancellation_event=Event())
    with authorization_scope(budget.cancellation_event):
        return write_text_to_focused_field(Mock(),CTX,text,budget=budget,operation=op)

def test_payload_preserves_literal_text():
    assert explicit_composition('escreva: O que é Neuroplasticidade?')=='O que é Neuroplasticidade?'
    assert explicit_composition('Não escreva: teste') is None
    assert explicit_composition('Como escrevo: teste?') is None
    assert explicit_composition('escreva: ') is None

def test_insertion_has_separate_verification_and_no_submit():
    op=Mock(side_effect=[ACTIVE,WRITTEN,VERIFIED])
    result=run(op)
    assert result['status']=='EFFECT_VERIFIED'
    assert result['composition_receipt']['submit_requested'] is False
    assert [call.args[2] for call in op.call_args_list]==['field_active','field_write','field_verify']
    assert op.call_args_list[1].kwargs['data']['text']=='retorne a mensagem teste completo apenas 47489'

def test_no_focus_or_nonempty_draft_never_writes():
    for active in ({**ACTIVE,'focused':False},{**ACTIVE,'empty':False}):
        op=Mock(return_value=active)
        assert run(op)['status']=='TARGET_REQUIRED'
        assert op.call_count==1

def test_uncertain_effect_is_not_repeated():
    op=Mock(side_effect=[ACTIVE,WRITTEN,{**VERIFIED,'exact':False}])
    assert run(op)['status']=='GOAL_UNVERIFIED'
    assert op.call_count==3
