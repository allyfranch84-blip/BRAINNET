import json
from unittest.mock import Mock, MagicMock
import pytest
from cognitive_apprenticeship import Apprenticeship,abstract_receipt,packet,command,visual_model_inventory

def failure():
    return {'status':'TARGET_REQUIRED','reply':'private message',
        'situated_goal':{'goal':'move_to_control','window_app':'private.exe','target_reference':'private text',
            'target_role':'text_entry','target_concept':'message_composer','window_verified':True,
            'visual_status':'VISUAL_UNAVAILABLE','visual_diagnostic':{'stage':'INFERENCE','http_status':404,
            'error':'secret'},'visual_box':[0,10,20,30]}}

def proposal(ident,role='architect',hypothesis='model_missing'):
    return json.dumps({'case':ident,'role':role,'check':'visual_model_inventory','hypothesis':hypothesis})

def test_receipt_abstraction_and_persistence(tmp_path):
    path=tmp_path/'cases.db';s=Apprenticeship(path)
    ident=s.record(failure());assert ident
    card=packet(Apprenticeship(path).get(ident));raw=json.dumps(card)
    assert 'private' not in raw and 'secret' not in raw and 'visual_box' not in raw
    assert card['evidence']['http_status']==404
    assert card['evidence']['concept']=='message_composer'
    assert not card['action_authorized']
    assert s.record({'status':'EFFECT_VERIFIED'}) is None

def test_teachers_disagree_and_local_probe_distinguishes_hypotheses(tmp_path):
    s=Apprenticeship(tmp_path/'cases.db');ident=s.record(failure())
    s.propose(proposal(ident))
    s.propose(proposal(ident,'reviewer','model_present'))
    s.propose(proposal(ident,'implementer','model_missing'))
    assert all(x['status']=='UNTESTED' for x in s.get(ident)['proposals'])
    probe=Mock(return_value={'status':'MODEL_PRESENT'})
    r=s.investigate(ident,probe=probe);probe.assert_called_once()
    assert [x['status'] for x in r['proposals']]==['NOT_SUPPORTED_BY_PROBE','SUPPORTED_BY_PROBE','NOT_SUPPORTED_BY_PROBE']
    assert not r['experiment']['goal_verified']
    fresh=Apprenticeship(tmp_path/'cases.db')
    assert fresh.summary()['tested_cases']==1
    hint=fresh.hints(abstract_receipt(failure()))[0]
    assert hint['historical_status']=='MODEL_PRESENT' and hint['requires_revalidation']

def test_invalid_proposal_cannot_supply_commands_or_unknown_case():
    s=Apprenticeship();ident=s.record(failure())
    for raw in [proposal('missing'),json.dumps({**json.loads(proposal(ident)),'code':'import os'}),
                proposal(ident,hypothesis='run arbitrary command')]:
        with pytest.raises(ValueError):s.propose(raw)
    assert s.summary()['proposals']==0

def test_model_catalog_only_uses_local_endpoint_and_does_not_load():
    opener=MagicMock();response=opener.open.return_value.__enter__.return_value
    response.read.return_value=b'{"models":[{"name":"qwen3-vl:8b"}]}'
    r=visual_model_inventory(endpoint='http://localhost:11435/api/chat',model='qwen3-vl:8b',opener=opener)
    assert r['status']=='MODEL_PRESENT'
    req=opener.open.call_args.args[0]
    assert req.full_url=='http://127.0.0.1:11435/api/tags' and req.get_method()=='GET'
    assert visual_model_inventory(endpoint='http://localhost:11435/api/chat',model='missing',opener=opener)['status']=='MODEL_MISSING'
    opener.reset_mock()
    assert visual_model_inventory(endpoint='https://example.com/api/chat',model='x',opener=opener)['status']=='UNKNOWN'
    opener.open.assert_not_called()

def test_explicit_commands_and_no_implicit_experiment():
    s=Apprenticeship();ident=s.record(failure());probe=Mock(return_value={'status':'MODEL_MISSING'})
    assert command(s,'/colaboracao pacote',probe=probe)['status']=='OBSERVED'
    assert command(s,'/colaboracao proposta '+proposal(ident),probe=probe)['status']=='PROPOSAL_RECORDED'
    probe.assert_not_called()
    assert command(s,'/colaboracao verificar '+ident,probe=probe)['status']=='OBSERVED'
    probe.assert_called_once()

def test_non_visual_failure_not_misdiagnosed():
    s=Apprenticeship();r=failure();r['situated_goal']['visual_diagnostic']['stage']='CAPTURE'
    ident=s.record(r)
    assert packet(s.get(ident))['allowed_checks']=={}
    probe=Mock()
    with pytest.raises(ValueError):s.investigate(ident,probe=probe)
    probe.assert_not_called()

def test_bridge_routes_collaboration_without_inference_or_motor():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._cognitive_apprenticeship=Apprenticeship()
    b._budgeted_conversation=Mock(side_effect=AssertionError('no model needed'))
    b._execute_semantic_motor=Mock(side_effect=AssertionError('no motor'))
    r=b._send_command_impl('/colaboracao status')
    assert r['status']=='OBSERVED' and not r['dispatched']
    b._budgeted_conversation.assert_not_called()
    b._execute_semantic_motor.assert_not_called()


def test_http_error_is_not_proof_of_missing_model():
    import urllib.error
    opener=Mock()
    opener.open.side_effect=urllib.error.HTTPError('http://127.0.0.1:11435/api/tags',404,'not found',{},None)
    result=visual_model_inventory(endpoint='http://127.0.0.1:11435/api/chat',model='example',opener=opener)
    assert result['status']=='UNKNOWN'
