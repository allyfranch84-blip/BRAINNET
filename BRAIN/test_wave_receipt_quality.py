"""Receipt integrity diagnostics; no device, inference or action calls."""
from concurrent.futures import ThreadPoolExecutor
from temporal_evidence import TemporalEvidence, LOSS_CAPACITY


def quality(bus, source='spatial'):
    return bus.snapshot()['receipt_quality']['channels'][source]


def test_contention_visible_without_waiting_and_ages_out():
    now=[20.]; bus=TemporalEvidence(clock=lambda:now[0],window=5)
    with bus._lock:
        assert not bus.publish('spatial','OBSERVED',19.,20.)
        assert not bus.publish('spatial','OBSERVED',19.,20.)
    assert quality(bus)['contention_window_lower_bound']==2
    assert bus.snapshot()['channels']['spatial']['rejected']==0
    assert quality(bus,'uia')['contention_window_lower_bound']==0
    now[0]=26.
    assert quality(bus)['contention_window_lower_bound']==0
    assert not bus.snapshot()['receipt_quality']['complete_history_verified']


def test_parallel_drop_journal_bounded_and_reports_saturation():
    bus=TemporalEvidence(clock=lambda:20.)
    def producer():
        for _ in range(LOSS_CAPACITY):
            assert not bus.publish('spatial','OBSERVED',19.,20.)
    with ThreadPoolExecutor(max_workers=4) as pool:
        with bus._lock:
            futures=[pool.submit(producer) for _ in range(4)]
            for f in futures: f.result(timeout=2)
    q=quality(bus)
    assert q['contention_window_lower_bound']==LOSS_CAPACITY
    assert q['contention_buffer_at_capacity']
    assert len(bus._contention['spatial'])==LOSS_CAPACITY
    assert not bus.snapshot()['receipt_quality']['atomic_snapshot']


def test_rejection_reasons_preserve_existing_policy():
    bus=TemporalEvidence(clock=lambda:20.,window=5)
    assert bus.publish('spatial','OBSERVED',18.,19.)
    assert not bus.publish('spatial','OBSERVED',17.,18.)
    assert not bus.publish('spatial','OBSERVED',18.,19.)
    assert not bus.publish('spatial','OBSERVED',12.,13.)
    assert not bus.publish('spatial','private-fixture',19.,20.)
    assert quality(bus)['rejected_lifetime_by_reason']==dict(invalid=1,expired=1,out_of_order=1,equal_end=1)
    assert bus.snapshot()['channels']['spatial']['rejected']==4
    assert bus.snapshot()['channels']['spatial']['ended']==19.
    assert 'private-fixture' not in repr(bus.snapshot())


def test_delivery_statistics_only_retained_receipts():
    now=[20.]; bus=TemporalEvidence(clock=lambda:now[0],capacity=2,window=5)
    for end in (16.,17.,19.):
        assert bus.publish('spatial','OBSERVED',end-.1,end)
    q=quality(bus)
    assert q['retained_delivery_samples']==2
    assert q['retained_delivery_max_ms']==3000.
    assert q['retained_delivery_p95_ms']==3000.
    assert q['evicted_while_recent_lifetime']==1
    now[0]=26.
    assert bus.publish('spatial','OBSERVED',25.,26.)
    q=quality(bus)
    assert q['evicted_while_recent_lifetime']==1
    assert q['retained_delivery_samples']==1
    assert q['retained_delivery_max_ms']==0.
    assert quality(bus,'uia')['retained_delivery_p95_ms'] is None


def test_snapshot_diagnostics_do_not_mutate_internal_state():
    bus=TemporalEvidence(clock=lambda:20.)
    assert not bus.publish('spatial','invalid',19.,20.)
    q=quality(bus); q['rejected_lifetime_by_reason']['invalid']=999
    assert quality(bus)['rejected_lifetime_by_reason']['invalid']==1
    assert not bus.snapshot()['action_authorized']
