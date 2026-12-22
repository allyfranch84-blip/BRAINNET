import unittest
from temporal_evidence import TemporalEvidence, publish_temporal, observe_memory

class TemporalEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.now = 10.0
        self.b = TemporalEvidence(clock=lambda:self.now,capacity=2)

    def test_order_bounds_and_no_payload(self):
        self.assertTrue(self.b.publish("spatial","OBSERVED",9.7,9.8))
        self.assertFalse(self.b.publish("spatial","OBSERVED",9.4,9.5))
        self.assertFalse(self.b.publish("spatial","OBSERVED",9.8,11))
        self.assertFalse(self.b.publish("spatial","secret",9.8,9.9))
        self.assertTrue(self.b.publish("spatial","OBSERVED",9.8,9.9))
        self.assertTrue(self.b.publish("spatial","OBSERVED",9.9,10.0))
        c=self.b.snapshot()["channels"]["spatial"]
        self.assertEqual((c["accepted"],c["rejected"],c["evicted"]),(3,3,1))
        self.assertNotIn("secret",str(self.b.snapshot()))

    def test_candidate_and_not_causality(self):
        self.b.publish("visual_roi","CHANGED",9.7,9.8)
        self.b.publish("audio_output","OBSERVED",9.85,9.95)
        p=self.b.snapshot()["candidates"][0]
        self.assertAlmostEqual(p["gap_ms"],50)
        self.assertFalse(p["device_sync_verified"])
        self.assertFalse(p["causality_verified"])
        self.assertFalse(self.b.snapshot()["action_authorized"])

    def test_separated_and_stale(self):
        self.b.publish("visual_roi","BASELINE",9.0,9.1)
        self.b.publish("audio_output","OBSERVED",9.8,9.9)
        self.assertEqual(self.b.snapshot()["candidates"],[])
        self.now=12
        self.assertEqual(self.b.snapshot()["channels"]["visual_roi"]["status"],"STALE")

    def test_failure_invalidates_previous_candidate(self):
        self.b.publish("visual_roi","STABLE",9.5,9.8)
        self.b.publish("microphone","CAPTURED",9.6,9.9)
        self.assertEqual(len(self.b.snapshot()["candidates"]),1)
        self.b.publish("visual_roi","UNAVAILABLE",9.9,10)
        self.assertEqual(self.b.snapshot()["candidates"],[])

    def test_producer_does_not_block(self):
        with self.b._lock:
            self.assertFalse(self.b.publish("uia","OBSERVED",9.8,9.9))

    def test_missing_monitor(self):
        self.assertFalse(publish_temporal(object(),"uia","OBSERVED",1,2))

    def test_metrics_allowlist_and_zero(self):
        self.assertTrue(self.b.publish("visual_roi","STABLE",9.7,9.8,metrics={"changed_fraction":0,"mean_delta":3,"private":"secret"}))
        self.assertTrue(self.b.publish("audio_output","OBSERVED",9.8,9.9,metrics={"rms":.5,"peak":2,"clipped_fraction":float("nan")}))
        s=self.b.snapshot()
        self.assertEqual(s["history"]["visual_roi"][0]["metrics"],{"changed_fraction":0.0,"mean_delta":3.0})
        self.assertEqual(s["channels"]["audio_output"]["metrics"],{"rms":.5})
        self.assertNotIn("secret",str(s))

    def test_snapshot_does_not_expose_mutable_metrics(self):
        self.b.publish("visual_roi","CHANGED",9.7,9.8,metrics={"changed_fraction":.5})
        self.b.snapshot()["channels"]["visual_roi"]["metrics"]["changed_fraction"]=0
        self.assertEqual(self.b.snapshot()["channels"]["visual_roi"]["metrics"]["changed_fraction"],.5)

    def test_baseline_is_not_zero_measurement(self):
        self.b.publish("visual_roi","BASELINE",9.7,9.8,metrics={"changed_fraction":0})
        self.assertEqual(self.b.snapshot()["channels"]["visual_roi"]["metrics"],{})

    def test_memory_wrapper_preserves_return_and_errors(self):
        events=[]
        class Memory:
            temporal_observer=staticmethod(lambda *args: events.append(args))
            @observe_memory("pdag_recall", callback=True)
            def recall(self, value):
                if value == "raise":
                    raise ValueError("original")
                return value
        m=Memory()
        obj={"private":"original"}
        self.assertIs(m.recall(obj),obj)
        self.assertIsNone(m.recall(None))
        with self.assertRaisesRegex(ValueError,"original"):
            m.recall("raise")
        self.assertEqual([e[:2] for e in events],[("pdag_recall","OBSERVED"),("pdag_recall","EMPTY"),("pdag_recall","FAILED")])
        self.assertNotIn("private",str(events))

if __name__=="__main__":
    unittest.main()



def test_peripheral_samples_do_not_become_focal_audio_pairs():
    b=TemporalEvidence(clock=lambda:10.)
    assert b.publish('visual_peripheral','BASELINE',9.7,9.8,metrics={'private':'image'})
    assert b.publish('audio_output','OBSERVED',9.75,9.9)
    s=b.snapshot()
    assert s['candidates']==[]
    assert s['channels']['visual_roi']['status']=='UNAVAILABLE'
    assert s['channels']['visual_peripheral']['metrics']=={}
    assert s['concurrency']['groups']['perception']['intervals']==1
    assert any(p['a']=='perception' and p['b']=='audio' for p in s['concurrency']['pairs'])
    assert not s['concurrency']['parallel_execution_verified']



def test_peripheral_terminal_invalidation_survives_contention_and_equal_clock():
    from threading import Event,Thread
    b=TemporalEvidence(clock=lambda:10.)
    assert b.publish('visual_peripheral','STABLE',9.9,10.)
    entered=Event();finished=Event();result=[]
    def invalidate():
        entered.set()
        result.append(b.publish('visual_peripheral','CANCELLED',10.,10.,terminal=True))
        finished.set()
    with b._lock:
        t=Thread(target=invalidate)
        t.start()
        assert entered.wait(1.)
        assert not finished.is_set()
        # Hot-path producers still drop rather than wait on the lock.
        assert not b.publish('visual_peripheral','STABLE',9.9,10.)
    t.join(2.)
    assert not t.is_alive() and result==[True]
    assert b.snapshot()['channels']['visual_peripheral']['status']=='CANCELLED'
    assert not b.publish('visual_peripheral','STABLE',9.9,10.)
    assert not b.publish('audio_output','OBSERVED',9.9,10.,terminal=True)



def test_perceptual_hint_is_bounded_nonblocking_and_does_not_reuse_stale_receipts():
    now=[10.]
    b=TemporalEvidence(clock=lambda:now[0])
    assert b.publish('visual_peripheral','BASELINE',9.7,9.8)
    assert b.publish('audio_output','OBSERVED',9.8,9.9,metrics={'rms':.4})
    assert b.publish('host_inference','COMPLETED',9.,9.5)
    r=b.perceptual_hint()
    assert r['status']=='RECEIPTS_ONLY'
    assert r['channels']['visual_peripheral']=={'status':'BASELINE','age_ms':200}
    assert r['channels']['audio_output']=={'status':'OBSERVED','age_ms':100}
    assert 'rms' not in repr(r) and 'host_inference' not in repr(r)
    assert r['historical_receipts_only'] and r['requires_fresh_grounding']
    assert not r['same_source_verified'] and not r['action_authorized']
    with b._lock:
        assert b.perceptual_hint()['status']=='BUSY'
    assert b.publish('visual_peripheral','CANCELLED',10.,10.,terminal=True)
    assert b.perceptual_hint()['channels']['visual_peripheral']['status']=='CANCELLED'
    now[0]=15.
    r=b.perceptual_hint()
    assert r['status']=='UNAVAILABLE'
    assert r['channels']['audio_output']=={'status':'STALE'}



def test_peripheral_metrics_are_bounded_and_terminal_is_not_a_measurement():
    b=TemporalEvidence(clock=lambda:10.)
    assert b.publish('visual_peripheral','BASELINE',9.1,9.2,
                     metrics={'changed_fraction':0})
    assert b.snapshot()['channels']['visual_peripheral']['metrics']=={}
    assert b.publish('visual_peripheral','CHANGED',9.2,9.3,
                     metrics={'changed_fraction':.25,'mean_max_rgb_delta':10,'raw':'private'})
    assert b.snapshot()['channels']['visual_peripheral']['metrics']=={
        'changed_fraction':.25,'mean_max_rgb_delta':10.}
    assert b.publish('visual_peripheral','CHANGED',9.3,9.4,
                     metrics={'changed_fraction':2,'mean_max_rgb_delta':float('nan')})
    assert b.snapshot()['channels']['visual_peripheral']['metrics']=={}
    assert b.publish('visual_peripheral','CANCELLED',9.4,9.4,terminal=True,
                     metrics={'changed_fraction':0})
    assert b.snapshot()['channels']['visual_peripheral']['metrics']=={}
