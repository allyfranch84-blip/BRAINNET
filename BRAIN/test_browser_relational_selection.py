"""Structural selection transfer across domains; no browser or LLM needed."""
from unittest.mock import Mock
from browser_link_grounding import resolve_visible_link,visible_link_relations
from situated_web_intent import direct_relation_intent

def scene(labels,markers):
    return {'ok':True,'status':'OBSERVED','scroll':[0,0],'links':[
        {'url':'https://item'+str(j)+'.example.org/','label':label,
         'box':[10,40*j+10,100,40*j+30],'sponsored':marker}
        for j,(label,marker) in enumerate(zip(labels,markers),1)]}

def resolve(probe,rank=1,scope='all',second=None):
    ctx={'kind':'NATIVE_TAB','status':'LOADED'}
    op=Mock(side_effect=[probe,probe if second is None else second])
    host=Mock()
    result=resolve_visible_link(host,ctx,rank,results_only=True,rank_scope=scope,operation=op)
    host.call.assert_not_called()
    return result

def test_blocked_position_offers_observed_candidates_without_actuation():
    for labels in (['Software','Documentation','Community'],['Shoes','Catalog','Reviews'],['Book','Library','Publisher']):
        result=resolve(scene(labels,[True,False,False]))
        assert result['status']=='TARGET_REQUIRED' and result['link_rejection']=='sponsored'
        abstract=result['selection_abstraction']
        assert abstract['selected']['ordinal']==1 and abstract['alternatives'][0]['ordinal']==2
        assert abstract['alternatives'][0]['label']==labels[1] and not abstract['action_authorized']

def test_explicit_filtered_rank_keeps_original_position():
    result=resolve(scene(['A','B','C'],[True,False,False]),scope='unmarked')
    assert result['status']=='OBSERVED' and result['visible_ordinal']==2 and result['target']['label']=='B'

def test_changed_observation_rejects_and_does_not_propose():
    result=resolve(scene(['A','B'],[True,False]),second=scene(['A','C'],[True,False]))
    assert result['status']=='TARGET_CHANGED' and 'selection_abstraction' not in result

def test_filter_is_explicit_not_negated_action():
    assert direct_relation_intent('clique no primeiro resultado não patrocinado')['rank_scope']=='unmarked'
    assert direct_relation_intent('clique no primeiro link orgânico')['rank_scope']=='unmarked'
    assert direct_relation_intent('não clique no primeiro resultado orgânico') is None
    assert direct_relation_intent('clique no primeiro resultado patrocinado') is None
    assert direct_relation_intent('clique no primeiro link').get('rank_scope','all')=='all'

def test_filtered_rank_does_not_skip_unsafe_unmarked_member():
    probe=scene(['A','B','C'],[True,False,False])
    probe['links'][1]['url']='javascript:alert(1)'
    result=resolve(probe,scope='unmarked')
    assert result['status']=='TARGET_REQUIRED' and 'target' not in result
