import json
from unittest.mock import Mock
import pytest
from desktop_facts import direct_query,answer
from situated_desktop_intent import parse_goal,window_inventory

def evidence():
    topology={'status':'OBSERVED','monitors':[
        {'id':'DISPLAY1','rect':(0,0,1920,1080),'primary':True},
        {'id':'DISPLAY2','rect':(1920,0,3520,900),'primary':False}]}
    windows=[{'app':'ChatGPT.exe','hwnd':10,'pid':20,'started':1.,'rect':(0,0,1920,1048),'minimized':False,'owned':False},
             {'app':'Code.exe','hwnd':11,'pid':21,'started':2.,'rect':(1920,0,3520,868),'minimized':False,'owned':False}]
    return {'channels':{'windows':{'status':'OBSERVED'}},'windows':windows},topology

@pytest.mark.parametrize('text',['em qual monitor está o chat gpt?','Em que monitor está ChatGPT.exe?'])
def test_location_uses_current_window_not_model(text):
    snapshot,topology=evidence()
    result=answer(direct_query(text),snapshot,topology)
    assert result['status']=='OBSERVED'
    assert 'Monitor 1' in result['reply'] and 'Monitor 2' not in result['reply']
    assert not result['dispatched']

def test_inventory_describes_windows_not_monitor_specs():
    snapshot,topology=evidence()
    result=answer(direct_query('o que tem no monitor 1?'),snapshot,topology)
    assert 'ChatGPT.exe' in result['reply'] and 'Code.exe' not in result['reply']
    assert 'não uma leitura de pixels' in result['reply']

def test_dynamic_geometry_multiple_windows_and_partial_inventory():
    snapshot,topology=evidence()
    snapshot['windows'][0]['rect']=(1800,0,2500,800)
    snapshot['channels']['windows']['status']='PARTIAL'
    result=answer(direct_query('em qual monitor está o chat gpt?'),snapshot,topology)
    assert result['status']=='PARTIAL'
    assert result['window_locations'][0]['monitors']==['DISPLAY1','DISPLAY2']
    assert 'Monitor 1' in result['reply'] and 'Monitor 2' in result['reply']

def test_stale_or_missing_entity_not_inferred():
    snapshot,topology=evidence()
    assert answer(direct_query('em qual monitor está o Firefox?'),snapshot,topology)['status']=='TARGET_REQUIRED'
    snapshot['channels']['windows']['status']='STALE'
    assert answer(direct_query('em qual monitor está o chat gpt?'),snapshot,topology)['status']=='UNAVAILABLE'

@pytest.mark.parametrize('text',['mova o cursor até o monitor 1','no chat gpt aberto no monitor 1 vá até a barra de chat e clique nela','como clicar no chat gpt?','não mova o cursor'])
def test_no_motion_interception(text):
    assert direct_query(text) is None

def test_semantic_query_only_accepts_observed_reference():
    snapshot,topology=evidence()
    windows,monitors=window_inventory(snapshot,topology)
    def parse(action,window='',monitor=''):
        return parse_goal(json.dumps(dict(action=action,window=window,monitor=monitor,target='')),'onde está o aplicativo?',windows,monitors)
    assert parse('locate_window','w0')
    assert not parse('locate_window','w99')
    assert parse('inspect_monitor',monitor='m0')
    assert not parse('inspect_monitor',window='w0',monitor='m0')

@pytest.mark.parametrize('text',['em qual monitor está o chat gpt?','o que tem no monitor 1?'])
def test_bridge_answers_without_llm_motor_ocr_or_action(text):
    from test_v97r22_production import make_bridge
    b=make_bridge()
    snapshot,topology=evidence()
    b._kernel.perceptual_present=Mock(snapshot=Mock(return_value=snapshot))
    b._global_proprioception=Mock(snapshot=Mock(return_value=topology))
    b._budgeted_conversation=Mock(side_effect=AssertionError('no inference'))
    b._translate_desktop_goal=Mock(side_effect=AssertionError('no semantic inference'))
    b._execute_semantic_motor=Mock(side_effect=AssertionError('no motor'))
    b._read_visible_content=Mock(side_effect=AssertionError('no OCR'))
    result=b._send_command_impl(text)
    assert result['status']=='OBSERVED' and not result['dispatched']
    assert 'ChatGPT.exe' in result['reply']
    b._budgeted_conversation.assert_not_called()
    b._translate_desktop_goal.assert_not_called()
    b._execute_semantic_motor.assert_not_called()
    b._read_visible_content.assert_not_called()


def test_aliases_derived_from_executable_product_metadata():
    snapshot,topology=evidence()
    snapshot['windows'][1]['product_labels']=['Visual Studio Code']
    r=answer(direct_query('em qual monitor está o VS Code?'),snapshot,topology)
    assert r['status']=='OBSERVED'
    assert 'Monitor 2' in r['reply'] and 'metadados' in r['reply']

def test_ambiguous_abbreviation_does_not_select_an_app():
    snapshot,topology=evidence()
    snapshot['windows'][0]['product_labels']=['Visual Studio Code']
    snapshot['windows'][1]['product_labels']=['Virtual Studio Code']
    r=answer(direct_query('em qual monitor está o VS Code?'),snapshot,topology)
    assert r['status']=='TARGET_REQUIRED'
