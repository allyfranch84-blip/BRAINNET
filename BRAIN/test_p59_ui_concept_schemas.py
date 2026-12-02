from PIL import Image
from ui_concept_schemas import UIConceptSchemas,signature,project
from desktop_visual_grounding import locate
from test_p59_desktop_visual_grounding import WINDOW,MONITORS,PLAN,PROPOSAL,capture,mock_vision,budget
from unittest.mock import Mock
import urllib.error

def observation():
    return {'pixel_stability_verified':True,'attention_mode':'EXPLORATION','features':signature(Image.new('RGB',(800,600),'white')),
            'concept':'message_composer','context':'assistant_chat','relations':['conversation_history','send_control'],
            'box':(100,450,700,570),'roi':(0,0,800,600)}

def test_learn_predict_relative_geometry_without_actuation(tmp_path):
    path=tmp_path/'schemas.json';m=UIConceptSchemas(path);obs=observation()
    for i in range(3):assert m.learn({'app':'Editor.exe'},str(i),obs,native=i==0)
    assert not m.learn({'app':'Editor.exe'},'0',obs)
    m=UIConceptSchemas(path)
    hint=m.predict({'app':'Editor.exe'},obs['features'],'message_composer')
    assert hint['mode']=='INSTANCE_SCHEMA' and hint['support']==3
    assert not hint['action_authorized'] and not hint['semantic_verified']
    assert project(hint['box'],(-1600,0,0,1200))==(-1400,900,-200,1140)
    assert m.predict({'app':'Editor.exe'},obs['features'],'search_query')['mode']=='EXPLORATION'
    assert 'Editor.exe' not in path.read_text()
    assert not m.learn({'app':'Editor.exe'},'4',{**obs,'attention_mode':'INSTANCE_SCHEMA'})

def test_transfer_requires_multiple_apps_and_periodic_exploration():
    m=UIConceptSchemas();obs=observation()
    for i,app in enumerate(['A.exe','B.exe','A.exe']):assert m.learn({'app':app},str(i),obs)
    for _ in range(4):
        assert m.predict({'app':'C.exe'},obs['features'],'message_composer')['mode']=='TRANSFER_SCHEMA'
    assert m.predict({'app':'C.exe'},obs['features'],'message_composer')['mode']=='EXPLORATION'

def test_visual_diagnostic_identifies_http_failure():
    v=mock_vision()
    v._consultar_visual_json.side_effect=urllib.error.HTTPError('http://localhost',404,'not found',{},None)
    r=locate(WINDOW,MONITORS,PLAN,v,budget(),capture=capture,owner=lambda *_:True,valid=lambda _:True)
    assert r['status']=='VISUAL_UNAVAILABLE' and r['stage']=='INFERENCE' and r['http_status']==404

def test_functional_concept_cannot_substitute_search_for_composer():
    v=mock_vision();m=UIConceptSchemas()
    v._consultar_visual_json.return_value={**PROPOSAL,'concept':'search_query','context':'search','relations':['search_results'],'absence':'none'}
    r=locate(WINDOW,MONITORS,{**PLAN,'target_concept':'message_composer'},v,budget(),
             capture=capture,owner=lambda *_:True,valid=lambda _:True,memory=m)
    assert r['status']=='VISUAL_CONCEPT_MISMATCH'

def test_appearance_missing_reason_is_hypothesis_only():
    v=mock_vision();v._consultar_visual_json.return_value={'found':False,'absence':'ambiguous'}
    r=locate(WINDOW,MONITORS,PLAN,v,budget(),capture=capture,owner=lambda *_:True,valid=lambda _:True,memory=UIConceptSchemas())
    assert r['status']=='VISUAL_TARGET_UNCONFIRMED' and r['absence_hypothesis']=='ambiguous'
