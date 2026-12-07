import unittest
from temporal_evidence import TemporalEvidence, publish_temporal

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

if __name__=="__main__":
    unittest.main()
