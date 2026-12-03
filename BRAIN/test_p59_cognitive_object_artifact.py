import json
from unittest.mock import Mock
from concurrent.futures import Future
from threading import Event
from types import SimpleNamespace
from browser_composer_goal import BrowserComposerGoal,exact_field_reference
from situated_web_intent import parse_intent,explicit_click_reference
from cognitive_artifact_intent import artifact_intent

CTX={'url':'https://example.org/','tab_id':'tab','generation':1,'status':'LOADED'}
ROW={'id':1,'kind':'editable','role':'textbox','label':'Write a note','placeholder':'Escreva sua mensagem','box':[50,450,750,550]}
PROBE={'ok':True,'status':'OBSERVED','url':CTX['url'],'width':800,'height':600,'fields':[ROW]}
HIT={'ok':True,'status':'OBSERVED','field_match':True,'focused':True}

def test_literal_reference_is_unique_and_not_a_brand_rule():
    assert exact_field_reference('escreva sua mensagem',PROBE['fields'])==ROW
    assert exact_field_reference('WRITE A NOTE',PROBE['fields'])==ROW
    assert exact_field_reference('write',PROBE['fields']) is None
    assert exact_field_reference('Write a note',[ROW,{**ROW,'id':2}]) is None
    assert explicit_click_reference('Clique em Escreva sua mensagem')=='Escreva sua mensagem'
    assert explicit_click_reference('Qual é o campo?') is None
    assert explicit_click_reference('Não clique em Escreva sua mensagem') is None

def test_abstract_object_intent_is_not_a_fixed_command():
    def payload(action,target):
        return json.dumps({'action':action,'target':target,'domain':'','engine':'','rank':''})
    assert parse_intent(payload('activate_control','barra de chat'),'clique na barra de chat')['action']=='activate_control'
    assert parse_intent(payload('activate_control','editor de notas'),'foque o editor de notas')['action']=='activate_control'
    assert parse_intent(payload('activate_control','editor de notas'),'Qual é o editor de notas?')['action']=='conversation'
    assert parse_intent(payload('activate_control','inventado'),'clique no editor') is None
    assert parse_intent(payload('compose_text','o que é neuroplasticidade'),'escreva, o que é neuroplasticidade no Gemini')['action']=='compose_text'

def test_explicit_reference_focus_reuses_motor_without_model_or_composer_learning():
    def forbidden(*a):raise AssertionError('exact observed reference needs no inference')
    s=BrowserComposerGoal('',CTX,memory=None,infer=forbidden,launch=forbidden,deadline=45,
        cancelled=Event(),clock=lambda:0,reference='Escreva sua mensagem')
    op=Mock(side_effect=[PROBE,HIT,HIT]);host=Mock()
    host.call.side_effect=[{'ok':True,'request_id':'move'},
        {'ok':True,'status':'PATH_OBSERVED','trajectory':[[400,500]]},
        {'ok':True,'request_id':'click'},{'ok':True,'status':'EVENT_DISPATCHED'}]
    assert s.step(CTX,host,op)['stage']=='MOVE_COMPOSER'
    assert s.step(CTX,host,op)['stage']=='VERIFY_COMPOSER'
    r=s.step(CTX,host,op)
    assert r['editable_focus_verified'] and not r['schema_learned'] and r['identified_concept'] is None

def test_artifact_intent_routes_by_output_contract():
    assert artifact_intent('crie uma imagem de uma paisagem').kind=='image'
    assert artifact_intent('cire um diagrama do córtex pré-frontal').kind=='conceptual_visual'
    assert artifact_intent('crie um gráfico de uma série pública').kind=='factual_chart'
    assert artifact_intent('crie uma imagem no Paint') is None
    assert artifact_intent('Não crie um diagrama') is None

def test_unavailable_image_does_not_claim_generation():
    from test_v97r22_production import make_bridge
    b=make_bridge();b._budgeted_conversation=Mock(side_effect=AssertionError('no image provider'))
    r=b._send_command_impl('crie uma imagem de uma paisagem')
    assert r['code']=='IMAGE_PROVIDER_REQUIRED' and not r['artifact_goal']['verified']
    assert 'visual' not in r and not r['dispatched']
    b._budgeted_conversation.assert_not_called()
