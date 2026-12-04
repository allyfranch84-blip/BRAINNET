import json
import pytest
from moac_semantic import teacher_acquisition_unit

def row():
    return dict(subject='O rotor',predicate='causes',object='movimento',
        evidence='O rotor causa movimento.',negative=False,number='singular',conditions=[],context='')

def test_anchored_proposal_never_becomes_fact():
    r=teacher_acquisition_unit('O rotor causa movimento.',lambda _:json.dumps({'relations':[row()]}))
    assert len(r['proposals'])==1 and not r['truth_verified']
    assert r['proposals'][0]['start']==0

def test_hallucinated_roles_rejected():
    value=row();value['object']='calor'
    r=teacher_acquisition_unit('O rotor causa movimento.',lambda _:json.dumps({'relations':[value]}))
    assert not r['proposals'] and r['rejected'][0]['reason']=='ROLES_NOT_ALIGNED'

def test_duplicate_key_is_error():
    with pytest.raises(ValueError,match='DUPLICATE_TEACHER_KEY'):
        teacher_acquisition_unit('Fonte.',lambda _:'{"relations":[],"relations":[]}')
