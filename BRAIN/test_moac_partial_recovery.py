import json
import pytest
from moac_benchmark import recover_compact, PlanError
from moac_vehicle import realize
from conversation_policy import independent_question

def test_valid_relation_survives_invalid_function():
    rows=[{'s':'O rotor','n':'s','p':'part','o':'um eixo'},
          {'s':'O rotor','n':'s','p':'fn','o':'movimento'}]
    plan,audit=recover_compact(json.dumps({'r':rows}))
    assert audit['retained']==1 and audit['incomplete']
    assert audit['rejected'][0]['code']=='FUNCTION_REQUIRES_INFINITIVE'
    assert 'um eixo' in realize(plan,body_only=True)[0]

def test_redundant_wrapper_preserves_infinitive():
    row={'s':'O rotor','n':'s','p':'fn','o':'tem como função transmitir movimento'}
    plan,audit=recover_compact(json.dumps({'r':[row]}))
    assert audit['repairs']==[0] and not audit['incomplete']
    assert 'transmitir movimento' in realize(plan,body_only=True)[0]

def test_no_invented_relation_on_total_failure():
    with pytest.raises(PlanError):recover_compact('{"r":[{"bad":true}]}')

def test_internal_possessive_is_readonly_independent():
    assert independent_question('Explique a diferença entre uma fonte histórica e sua interpretação.')
    assert not independent_question('Explique sua resposta anterior.')
