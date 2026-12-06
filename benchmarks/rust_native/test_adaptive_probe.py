from unittest.mock import patch
import numpy as np
import pytest
from adaptive_probe import Profile, choose, describe, dense, shadow, calibrate


def data():
    rng = np.random.default_rng(19)
    m = np.exp(1j*rng.uniform(-np.pi,np.pi,(64,1000))).astype(np.complex64)
    q=m[0].copy(); mask=np.zeros(64,dtype=bool); mask[:8]=True
    return m,q,mask


def test_selection_and_copy_budget():
    sig=(1000,10000,50,1); p=Profile(sig,3.,.3,.2)
    assert choose(sig,p,max_copy_bytes=0,max_extra_ms=1)[0]=='spans'
    assert choose(sig,p,max_copy_bytes=5_000_000,max_extra_ms=1)[0]=='compact'
    assert choose(sig,p,max_copy_bytes=0,max_extra_ms=.1)[0]=='dense'
    assert choose(sig,p,max_copy_bytes=0,max_extra_ms=0)[0]=='dense'


def test_unknown_and_marginal_profile():
    sig=(1000,10000,50,1); p=Profile(sig,3.,2.9,2.95)
    assert choose(sig,None,max_copy_bytes=0,max_extra_ms=10)[1]=='uncalibrated'
    assert choose(sig,p,max_copy_bytes=0,max_extra_ms=10)[1]=='no_budgeted_gain'
    assert choose((1000,10000,50,48),p,max_copy_bytes=0,max_extra_ms=10)[1]=='uncalibrated'


@pytest.mark.parametrize('method',['spans','compact'])
def test_shadow_parity(method):
    m,q,e=data(); sig,_,_=describe(m,e)
    p=Profile(sig,3.,.1 if method=='spans' else .2,.1 if method=='compact' else .2)
    ids,scores,receipt=shadow(m,q,e,{sig:p},max_copy_bytes=1_000_000,max_extra_ms=1)
    expected=dense(m,q,e)
    np.testing.assert_array_equal(ids,expected[0]); np.testing.assert_array_equal(scores,expected[1])
    assert receipt['selected']==method and receipt['match'] is True


def test_mismatch_returns_reference():
    m,q,e=data(); sig,_,_=describe(m,e)
    with patch('adaptive_probe.alternative',return_value=(np.array([],dtype=np.intp),np.array([],dtype=np.float32))):
        ids,scores,receipt=shadow(m,q,e,{sig:Profile(sig,3.,.1,.2)},max_extra_ms=1)
    np.testing.assert_array_equal(ids,[0]); assert receipt['match'] is False
    np.testing.assert_array_equal(scores,dense(m,q,e)[1])


def test_mutation_changes_signature_no_stale_snapshot():
    m,q,e=data(); sig,_,_=describe(m,e); p=Profile(sig,3.,.1,.2)
    m[0]=-q
    ids,_,receipt=shadow(m,q,e,{sig:p},max_extra_ms=1)
    assert len(ids)==0 and receipt['match'] is True
    e[8]=True
    assert shadow(m,q,e,{sig:p},max_extra_ms=1)[2]['reason']=='uncalibrated'


def test_no_eligible_and_noncontiguous():
    m,q,e=data(); e[:]=False
    ids,scores,r=shadow(m[:,::-1],q[::-1],e,{})
    assert not len(ids) and not len(scores) and r['selected']=='dense'


def test_threshold_reference_and_nonfinite():
    q=np.ones(1000,dtype=np.complex64); m=np.array([[.69999+0j]*1000,[.70001+0j]*1000,[complex(float('nan'),0)]*1000],dtype=np.complex64)
    e=np.ones(3,dtype=bool); sig,_,_=describe(m,e)
    ids,scores,_=shadow(m,q,e,{sig:Profile(sig,3.,.1,.2)},max_extra_ms=1)
    np.testing.assert_array_equal(ids,dense(m,q,e)[0]); np.testing.assert_array_equal(scores,dense(m,q,e)[1])


def test_invalid_input():
    m,q,e=data()
    with pytest.raises(ValueError): shadow(m,q.astype(np.complex128),e,{})
    with pytest.raises(ValueError): shadow(m,q,e,{},max_copy_bytes=-1)
    with pytest.raises(ValueError): Profile((1,1,1,1),float('nan'),0.,0.)
    with pytest.raises(ValueError): shadow(m,q,e,{},max_extra_ms=float('inf'))


def test_calibration():
    m,q,e=data(); p=calibrate(m,q,e,repeats=2)
    assert p.signature==describe(m,e)[0] and min(p.dense_ms,p.span_ms,p.compact_ms)>=0
