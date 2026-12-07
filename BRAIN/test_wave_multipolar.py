import json
import numpy as np
import pytest
from wave_multipolar import encode,decode,keyed_bundle,keyed_recover,probe,signed_cosines


@pytest.mark.parametrize('k',[2,3,4,8,16])
def test_full_roundtrip(k):
    r=np.random.default_rng(1)
    a=(r.normal(size=(k,128))+1j*r.normal(size=(k,128))).astype(np.complex64)
    c=encode(a)
    assert c.nbytes==a.nbytes
    np.testing.assert_allclose(decode(c,k),a,atol=1e-6)
    np.testing.assert_allclose(np.linalg.norm(c),np.linalg.norm(a),rtol=1e-6)


def test_truncation_is_lossy_and_same_budget():
    a=np.eye(4,dtype=np.complex64)
    c=encode(a,1)
    b=keyed_bundle(a,1)
    assert c.nbytes==b.nbytes==a.nbytes//4
    assert probe(a,1)['relative_error']>0
    np.testing.assert_allclose(decode(c,4),np.full((4,4),.25),atol=1e-6)
    json.dumps(probe(a,1),allow_nan=False)


def test_correlated_channels_compress():
    a=np.tile(np.exp(1j*np.arange(64)),(8,1))
    assert probe(a,1)['relative_error']<1e-6


def test_keyed_full_budget_recovers_unit_phasors():
    a=np.exp(1j*np.random.default_rng(4).uniform(-np.pi,np.pi,(4,512))).astype(np.complex64)
    b=keyed_recover(keyed_bundle(a,4),4)
    np.testing.assert_allclose(signed_cosines(a,b),1,atol=1e-6)


@pytest.mark.parametrize('bad',[np.ones((1,2)),np.ones((17,2)),np.array([[1,np.nan],[2,3]])])
def test_invalid(bad):
    with pytest.raises(ValueError): encode(bad)


def test_invalid_modes():
    with pytest.raises(ValueError): encode(np.ones((3,4)),4)
    with pytest.raises(ValueError): decode(np.ones((3,4)),2)
