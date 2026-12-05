from fundamental_concepts import classify, induce_category, retrieve_explanation
from moac_conceptual_memory import ConceptualIndex


def test_toggle_followup_requires_matching_purpose():
    from fundamental_concepts import propose_toggle_transfer
    from ui_scene_graph import build_scene_graph

    class PriorExperience:
        def query(self, *args, **kwargs):
            return [{'unit_id': 'prior'}]

    for purposes, expected in [([False, True], 'TRANSFER_HYPOTHESIS'),
                               ([True, True], 'AMBIGUOUS'), ([False], 'ABSTAIN')]:
        scene = build_scene_graph(app={'process_name': 'fixture'},
            frame={'registration_id': 'followup'}, dom=[
                {'role': 'button', 'bbox': [i*20, 0, i*20+10, 10],
                 'registration_id': 'followup', 'coordinate_space': 'viewport_css',
                 'state': {'enabled': True, 'pressed': False, 'purpose_match': match}}
                for i, match in enumerate(purposes)])
        result = propose_toggle_transfer(PriorExperience(), scene, require_purpose=True)
        assert result['status'] == expected
        assert result['effect_verified'] is False


def test_continuity_distinguishes_prediction_absence_and_ambiguity():
    from fundamental_concepts import assess_continuity
    past=[{'bounds':[0,0,10,10]},{'bounds':[10,0,20,10]}]
    resized={'bounds':[18,-2,32,12]}
    found=assess_continuity(past,[resized],radius=4)
    assert found['status']=='CONTINUITY_HYPOTHESIS'
    assert found['predicted_center']==(25,5)
    assert found['identity_verified'] is False
    assert assess_continuity(past,[],radius=4)['status']=='UNKNOWN'
    assert assess_continuity(past,[resized,resized],radius=4)['status']=='AMBIGUOUS'
    assert assess_continuity(past,[{'bounds':[80,0,90,10]}],radius=4)['status']=='ABSTAIN'


def test_induced_category_is_persisted_and_handles_new_observations(tmp_path):
    path = tmp_path / 'existing-hmem-fixture.db'
    category = induce_category(ConceptualIndex(path), [
        {'id':'a','properties':{'shape':'round','color':'blue'}},
        {'id':'b','properties':{'shape':'round','color':'green'}},
        {'id':'c','properties':{'shape':'square','color':'yellow'}},
    ])
    assert category['invariants'] == {'shape':'round'}
    assert classify({'shape':'round','color':'red'}, category['invariants']) == 'MATCH'
    assert classify({'shape':'triangle'}, category['invariants']) == 'CONTRAEXAMPLE'
    assert classify({'color':'blue'}, category['invariants']) == 'ABSTAIN'
    result = retrieve_explanation(ConceptualIndex(path), 'Explique '+category['name'])
    assert result['status'] == 'CATEGORY_RECALLED'
    assert result['facts_verified'] is False
