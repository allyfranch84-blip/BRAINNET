from concurrent.futures import Future
from threading import Event
from unittest.mock import Mock
from browser_composer_goal import BrowserComposerGoal, ComposerAttention, field_script

URL='https://assistant.example.org/app?source=redirect'
CTX={'url':URL,'generation':2,'tab_id':'tab','status':'LOADED'}
ROW={'id':1,'kind':'editable','role':'textbox','label':'Compose','placeholder':'Ask','box':[50,450,750,550]}
PROBE={'ok':True,'status':'OBSERVED','url':URL,'width':800,'height':600,'fields':[ROW]}
HIT={'ok':True,'status':'OBSERVED','field_match':True,'focused':True}
def immediate(fn):
    f=Future();f.set_result(fn());return f

def goal(memory,model):
    return BrowserComposerGoal('Example Assistant',CTX,memory=memory,infer=model,
        launch=immediate,deadline=45,cancelled=Event(),clock=lambda:0)

def test_verified_focus_learns_and_focal_recall_survives_restart(tmp_path):
    path=tmp_path/'schema.json';mem=ComposerAttention(path)
    host=Mock()
    host.call.side_effect=[{'ok':True,'request_id':'move'},
        {'ok':True,'status':'PATH_OBSERVED','trajectory':[[400,500]]},
        {'ok':True,'request_id':'click'},{'ok':True,'status':'EVENT_DISPATCHED'}]
    op=Mock(side_effect=[PROBE,HIT,HIT]);infer=Mock(return_value='{"id":1}')
    s=goal(mem,infer)
    for _ in range(4):r=s.step(CTX,host,op)
    assert r['stage']=='COMPOSER_FOCUSED' and r['composer_focus_verified'] and r['schema_learned']
    assert infer.call_count==1
    assert 'Compose' not in path.read_text() and URL not in path.read_text()
    mem=ComposerAttention(path)
    assert mem.recall('Example Assistant',URL)['concept']=='message_composer'
    host=Mock();host.call.return_value={'ok':True,'request_id':'move'}
    op=Mock(side_effect=[PROBE,HIT]);model=Mock(side_effect=AssertionError('focal path should not infer'))
    r=goal(mem,model).step(CTX,host,op)
    assert r['stage']=='MOVE_COMPOSER' and r['attention_mode']=='FOCAL_REVALIDATED'
    assert op.call_args_list[0].kwargs['data']['region']
    model.assert_not_called()

def test_memory_rejects_unfocused_field(tmp_path):
    mem=ComposerAttention(tmp_path/'schema.json')
    assert not mem.learn('Example Assistant',URL,ROW,PROBE,{**HIT,'focused':False})
    assert mem.recall('Example Assistant',URL) is None

def test_changed_focal_descriptor_returns_to_exploration(tmp_path):
    mem=ComposerAttention(tmp_path/'schema.json')
    assert mem.learn('Example Assistant',URL,ROW,PROBE,HIT)
    infer=Mock(return_value='{"id":0}');s=goal(mem,infer)
    changed={**PROBE,'fields':[{**ROW,'label':'Search'}]}
    op=Mock(side_effect=[changed,changed]);host=Mock()
    assert s.step(CTX,host,op)['stage']=='EVALUATE_COMPOSER'
    assert s.step(CTX,host,op)['stage']=='COMPOSER_UNCONFIRMED'
    host.call.assert_not_called()
    infer.assert_called_once()

def test_script_probes_only_and_revalidates_active_element():
    script=field_script('field_hit',URL,{'x':400,'y':500,'field':ROW})
    assert 'document.activeElement' in script and 'elementFromPoint' in script
    assert '__ARGS__' not in script


def test_route_memory_requires_both_effects(tmp_path):
    from browser_composer_goal import link_descriptor
    path=tmp_path/'schema.json';mem=ComposerAttention(path)
    target={'href':'https://assistant.example.org/','label':'Example Assistant','box':[50,100,250,150]}
    point={'width':800,'height':600}
    search='https://search.example.org/?q=Example'
    assert not mem.learn_route('Example',search,target,point,composer_verified=True)
    assert not mem.recall_route('Example',search)
    assert mem.learn_route('Example',search,target,point,composer_verified=True,destination_observed=True)
    route=ComposerAttention(path).recall_route('Example',search)
    assert route['concept']=='service_entry' and route['descriptor']==link_descriptor(target)
    assert 'assistant.example.org' not in path.read_text()


def test_observed_absence_is_recoverable_but_transport_failure_is_not():
    empty={**PROBE,'fields':[]}
    for probe,expected in [(empty,'NO_EXPECTED_AFFORDANCE'),({'ok':False,'status':'UNAVAILABLE'},None)]:
        s=goal(None,Mock())
        host=Mock();op=Mock(return_value=probe)
        for _ in range(3):r=s.step(CTX,host,op)
        assert r['stage']=='COMPOSER_UNCONFIRMED' and r['recovery_reason']==expected
        host.call.assert_not_called()


def test_composer_uses_observed_hit_point_not_box_center():
    row={**ROW,'point':[75,470],'nearby_controls':[{'role':'button','label':'Send'}]}
    probe={**PROBE,'fields':[row]}
    host=Mock();host.call.return_value={'ok':True,'request_id':'move'}
    op=Mock(side_effect=[probe,HIT]);infer=Mock(return_value='{"id":1}')
    s=goal(None,infer)
    assert s.step(CTX,host,op)['stage']=='EVALUATE_COMPOSER'
    assert s.step(CTX,host,op)['stage']=='MOVE_COMPOSER'
    assert host.call.call_args.args[2]['points'][-1]==[75,470]
    assert 'Send' in infer.call_args.args[0]

def test_field_script_collects_nested_metadata_and_actual_hit():
    script=field_script('field_probe',URL,{})
    assert 'aria-labelledby' in script and 'hint(nested)' in script
    assert 'nearby_controls' in script and 'editorAt(x,y)===e' in script
    assert 'e.value' not in script
