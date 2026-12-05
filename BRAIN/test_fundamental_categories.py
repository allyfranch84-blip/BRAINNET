from fundamental_concepts import classify, induce_category, retrieve_explanation
from moac_conceptual_memory import ConceptualIndex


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
