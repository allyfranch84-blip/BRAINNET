import pytest
from retention_probe import assess


def test_age_reduces_accessibility_not_evidence():
    a = assess(age_days=0, importance=.5, reactivations=0)
    b = assess(age_days=352, importance=.5, reactivations=0)
    assert a.state == 'ACTIVE' and b.state == 'COLD'
    assert a.priority > b.priority >= 0 and not b.deletion_allowed


def test_reactivation_and_importance():
    base = assess(age_days=90, importance=.3, reactivations=0)
    repeated = assess(age_days=90, importance=.3, reactivations=3)
    important = assess(age_days=90, importance=.9, reactivations=0)
    assert repeated.priority > base.priority and important.priority > base.priority
    assert assess(age_days=0, importance=.3, reactivations=3).state == 'ACTIVE'


def test_protection_independent_of_score():
    a = assess(age_days=10000, importance=0, reactivations=0, dependency=True)
    b = assess(age_days=10000, importance=0, reactivations=0, pinned=True)
    assert a.protected and b.protected and a.state == 'COLD'
    assert not a.deletion_allowed and not b.deletion_allowed


def test_reinforcement_bounded():
    a = assess(age_days=30, importance=.5, reactivations=32)
    b = assess(age_days=30, importance=.5, reactivations=10**100)
    assert a == b


@pytest.mark.parametrize('overrides', [dict(age_days=-1), dict(age_days=float('nan')),
    dict(importance=1.1), dict(importance=float('inf')), dict(reactivations=True),
    dict(reactivations=-1), dict(pinned=1)])
def test_bad_metadata(overrides):
    args = dict(age_days=1, importance=.5, reactivations=0)
    args.update(overrides)
    with pytest.raises(ValueError):
        assess(**args)
