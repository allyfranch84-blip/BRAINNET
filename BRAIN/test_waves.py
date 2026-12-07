import unittest
import numpy as np
from waves import WaveMonitor, harmonic_encode, harmonic_decode, evolve_phasors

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

if __name__ == "__main__":
    unittest.main()
