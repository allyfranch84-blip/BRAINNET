import unittest
import numpy as np
from waves import WaveMonitor, WaveTimeline, harmonic_encode, harmonic_decode, evolve_phasors

class WavesTests(unittest.TestCase):
    def test_sample_and_throttle(self):
        now = [10.]
        m = WaveMonitor(samples=8, clock=lambda: now[0])
        z = np.exp(1j*np.arange(100))
        self.assertEqual(m.snapshot()["status"], "EMPTY")
        self.assertIs(m.observe("binding", z), z)
        c = m.snapshot()["channels"][0]
        np.testing.assert_allclose(c["real"], z[c["indices"]].real)
        np.testing.assert_allclose(c["imag"], z[c["indices"]].imag)
        m.observe("binding", -z)
        self.assertEqual(m.snapshot()["channels"][0]["sequence"], 1)
        now[0] += 1
        m.observe("binding", -z)
        self.assertEqual(m.snapshot()["channels"][0]["sequence"], 2)

    def test_invalid_and_separate_groups(self):
        m = WaveMonitor()
        m.observe("binding", np.array([np.nan]))
        self.assertEqual(m.snapshot()["status"], "EMPTY")
        m.observe("binding", np.ones(10))
        m.observe("bundling", np.ones(10))
        self.assertEqual({c["group"] for c in m.snapshot()["channels"]}, {"association", "composition"})

    def test_harmonic_roundtrip(self):
        rng = np.random.default_rng(42)
        for n in (3, 4, 8, 17):
            a = rng.normal(size=(12,n))
            np.testing.assert_allclose(harmonic_decode(harmonic_encode(a), n), a, atol=1e-12)

    def test_phase_evolution(self):
        z = np.array([1+0j, 2j])
        np.testing.assert_allclose(evolve_phasors(z, [1,2], .25), [1j,-2j], atol=1e-12)
        np.testing.assert_allclose(np.abs(evolve_phasors(z, [1,2], .123)), np.abs(z))

    def test_timeline_privacy_bounds_and_clock(self):
        now = [5.]
        t = WaveTimeline(clock=lambda: now[0], capacity=2)
        t.bridge_event("aios:stream", {"source":"MOACMemory","state":"STREAMING","text":"private","task_id":"secret"})
        t.bridge_event("aios:stream", {"source":"unknown","state":"STREAMING"})
        t.bridge_event("aios:task", {"phase":"PROCESSING"})
        t.record("interface", "scene_observed", started_at=4.5)
        s = t.snapshot()
        self.assertEqual(s["sequence"], 3)
        self.assertEqual(len(s["events"]), 2)
        self.assertEqual(s["events"][-1]["duration_ms"], 500)
        self.assertNotIn("private", str(s))
        self.assertNotIn("secret", str(s))
        now[0] += 31
        self.assertEqual(t.snapshot()["events"], [])

    def test_monitor_exposes_timeline(self):
        m = WaveMonitor()
        m.timeline.bridge_event("aios:reasoning", {"kind":"model_selected"})
        self.assertEqual(m.snapshot()["timeline"]["events"][0]["group"], "reasoning")

    def test_monitor_active_field_uses_full_vector_and_decay(self):
        now = [10.]
        m = WaveMonitor(samples=8, clock=lambda: now[0])
        z = np.ones(10000, dtype=np.complex64)
        self.assertIs(m.observe("binding", z), z)
        s = m.snapshot()["active"]
        self.assertEqual(s["dimensions"], 10000)
        self.assertEqual(s["retained_bytes"], 80000)
        self.assertEqual(len(s["field"]["real"]), 8)
        self.assertAlmostEqual(s["field"]["rms"], .2, places=6)
        now[0] += 2
        self.assertAlmostEqual(m.snapshot()["active"]["field"]["rms"], .1, places=6)
        now[0] += 11
        self.assertEqual(m.snapshot()["active"]["status"], "EMPTY")

if __name__ == "__main__":
    unittest.main()
