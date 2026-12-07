from threading import Event
from time import monotonic
from perceptual_present import PerceptualPresent
from temporal_evidence import TemporalEvidence
from wave_concurrency import perception_during_inference


def test_union_and_receipt_quality():
    def row(start,end,received,status):
        return dict(started=start,ended=end,received_at=received,status=status)
    h={'host_inference':[row(10,14,14,'COMPLETED'),row(13,16,16,'COMPLETED'),row(17,19,19,'PARTIAL')],
       'spatial':[row(9,10,11,'OBSERVED'),row(11,12,12,'OBSERVED'),row(13,14,14,'UNAVAILABLE'),row(17,18,18,'OBSERVED')]}
    r=perception_during_inference(h,20,30)
    assert r['host_interval_ms']==6000 and r['intervals']==1
    assert r['sources']['spatial']==dict(receipts=3,acquired_and_delivered=1,max_gap_ms=4000)
    assert r['sources']['audio_output']['max_gap_ms']==6000
    assert not r['physical_parallelism_verified']


def test_no_confirmed_interval():
    t=TemporalEvidence(clock=lambda:20.)
    t.publish('host_inference','PARTIAL',10.,15.)
    r=t.snapshot()['perceptual_continuity']
    assert r['status']=='NO_CONFIRMED_HOST_INTERVAL' and r['sources']['uia']['max_gap_ms'] is None


def test_stop_clears_and_rejects_late_result():
    entered=Event();release=Event();seen=[]
    def read():
        entered.set(); release.wait(2.);return {'foreground':123}
    p=PerceptualPresent(None,spatial=read,on_sample=lambda *a:seen.append(a));p.readers={'spatial':read}
    p.start()
    try:
        assert entered.wait(1.)
        assert not p.stop(timeout=.01)
        assert p.snapshot()['foreground'] is None
        p.start();assert len(p._threads)==1 and p._stop.is_set()
    finally:release.set();assert p.stop(timeout=2.)
    assert not seen and p.snapshot()['foreground'] is None


def test_restart_invalidates_old_samples():
    p=PerceptualPresent(None)
    p.publish('spatial',{'foreground':42},monotonic(),monotonic())
    assert p.snapshot()['foreground']==42
    assert p.stop() and not p.publish('spatial',{'foreground':43},monotonic(),monotonic())
    p.readers={};p.start()
    assert p.snapshot()['foreground'] is None
    assert p.publish('spatial',{'foreground':44},monotonic(),monotonic())
    assert p.snapshot()['foreground']==44
    p.stop()


def test_existing_perception_thread_during_wait():
    t=TemporalEvidence();samples=Event()
    def emit(*args):
        t.publish(*args);samples.set()
    p=PerceptualPresent(None,spatial=lambda:{'foreground':1},on_sample=emit)
    p.readers={'spatial':p.readers['spatial']};p.intervals['spatial']=.01
    start=monotonic();p.start()
    try:assert samples.wait(1.)
    finally:assert p.stop()
    end=monotonic();t.publish('host_inference','COMPLETED',start,end)
    r=t.snapshot()['perceptual_continuity']
    assert r['sources']['spatial']['acquired_and_delivered']>=1
    assert not r['physical_parallelism_verified']
