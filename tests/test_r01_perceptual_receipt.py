"""R01: deterministic sensor fixtures; no Windows, screenshots, network or LLM."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'BRAIN'))
from perceptual_present import PerceptualPresent


class TestPerceptualReceipt(unittest.TestCase):
    def setUp(self):
        self.now = 10.0
        self.present = PerceptualPresent(None, clock=lambda: self.now)

    def seed(self, status='OBSERVED'):
        identity = {'hwnd': 7, 'pid': 8, 'started': 1.0}
        self.present.publish('spatial', {'foreground': 7, 'private': 'secret'}, 9.8, 9.9)
        self.present.publish('windows', {'windows': [{**identity, 'owned': False,
                             'minimized': False, 'app': 'secret-app'}]}, 9.7, 9.9)
        self.present.publish('uia', {'window': identity, 'types': {'Button': 1},
                             'private': 'secret-text'}, 9.6, 9.9, status=status)

    def test_no_samples(self):
        receipt = self.present.observation_receipt()
        self.assertEqual(receipt['version'], 0)
        self.assertEqual(receipt['focus_state'], 'UNKNOWN')
        self.assertTrue(all(c['status'] == 'UNAVAILABLE' for c in receipt['channels'].values()))
        self.assertFalse(receipt['action_authorized'])

    def test_receipt_is_metadata_only_and_does_not_poll(self):
        self.seed()
        self.present.readers = {k: lambda: self.fail('unexpected poll') for k in self.present.readers}
        r = self.present.observation_receipt()
        self.assertEqual(r['schema'], 'brainnet.perceptual_present.receipt.v1')
        self.assertEqual(r['channels']['uia']['status'], 'OBSERVED')
        self.assertEqual(r['channels']['uia']['started'], 9.6)
        self.assertEqual(r['channels']['uia']['age_ms'], 100.0)
        self.assertTrue(r['requires_revalidation'])
        self.assertNotIn('secret', repr(r))
        self.assertFalse(r['action_authorized'])
        self.assertEqual(r['version'], self.present.observation_receipt()['version'])

    def test_partial_uia_revalidated_on_focus_change(self):
        self.seed('PARTIAL')
        self.assertEqual(self.present.observation_receipt()['channels']['uia']['status'], 'PARTIAL')
        self.present.publish('spatial', {'foreground': 9}, 9.9, 10.0)
        self.assertEqual(self.present.observation_receipt()['channels']['uia']['status'], 'CONTEXT_CHANGED')

    def test_stale_and_out_of_order(self):
        self.seed()
        self.assertFalse(self.present.publish('uia', {}, 9.0, 9.1))
        self.now = 20.0
        r = self.present.observation_receipt()
        self.assertTrue(all(c['status'] == 'STALE' for c in r['channels'].values()))
        self.assertEqual(r['focus_state'], 'UNKNOWN')

    def test_invalid_timestamps(self):
        for start, end in [(float('nan'), 10), (0, float('inf')), (True, 10), (10, 9)]:
            with self.subTest(start=start, end=end):
                with self.assertRaises(ValueError):
                    self.present.publish('uia', {}, start, end)
        self.assertEqual(self.present.observation_receipt()['version'], 0)

    def test_worker_preserves_unavailable_status(self):
        def read():
            self.present._stop.set()
            return {'status': 'NO_EXTERNAL_FOREGROUND'}
        self.present.readers['uia'] = read
        self.present._loop('uia')
        self.assertEqual(self.present._channels['uia']['status'], 'NO_EXTERNAL_FOREGROUND')
        self.assertEqual(self.present.observation_receipt()['channels']['uia']['status'],
                         'NO_EXTERNAL_FOREGROUND')


if __name__ == '__main__':
    unittest.main()
