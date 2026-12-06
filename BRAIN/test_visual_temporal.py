import unittest
from PIL import Image, ImageDraw
from visual_temporal import TemporalRegion


class TestTemporalRegion(unittest.TestCase):
    def setUp(self):
        self.now = 10.0
        self.observer = TemporalRegion(clock=lambda: self.now)
        self.app = {'hwnd': 7, 'pid': 8, 'process_started': 1.0,
                    'window_rect': (0, 0, 640, 480)}
        self.image = Image.new('RGB', (64, 64))
        self.calls = 0
        self.ctx = dict(self.app)

    def capture(self, roi):
        self.calls += 1
        return self.image.copy()

    def sample(self, **overrides):
        args = dict(app=self.app, roi=(0, 0, 64, 64), context=lambda: self.ctx,
                    capture=self.capture, process_started=lambda pid: 1.0, authorized=True)
        args.update(overrides)
        return self.observer.sample(**args)

    def advance(self, seconds=.25):
        self.now += seconds

    def test_baseline_stable_local_change(self):
        self.assertEqual(self.sample()['status'], 'BASELINE')
        self.advance()
        self.assertEqual(self.sample()['status'], 'STABLE')
        ImageDraw.Draw(self.image).rectangle((16, 16, 31, 31), fill='white')
        self.advance()
        r = self.sample()
        self.assertEqual(r['status'], 'CHANGED')
        self.assertGreater(r['changed_fraction'], 0)
        self.assertLess(r['changed_fraction'], .25)
        self.assertFalse(r['action_authorized'])
        self.assertIsNotNone(r['changed_grid_bbox'])
        self.assertEqual(r['llm_calls'], 0)

    def test_rate_and_gap(self):
        self.sample()
        self.assertEqual(self.sample()['status'], 'RATE_LIMITED')
        self.assertEqual(self.calls, 1)
        self.advance(3)
        self.assertEqual(self.sample()['status'], 'BASELINE')

    def test_revocation_clears(self):
        self.sample()
        self.assertEqual(self.sample(authorized=False)['status'], 'AUTHORIZATION_REQUIRED')
        self.advance()
        self.assertEqual(self.sample()['status'], 'BASELINE')
        self.assertEqual(self.calls, 2)

    def test_invalid_bounds_no_capture(self):
        self.assertEqual(self.sample(roi=(-1, 0, 64, 64))['status'], 'INVALID_TARGET')
        self.assertEqual(self.sample(roi=(0, 0, 641, 480))['status'], 'INVALID_TARGET')
        self.assertEqual(self.calls, 0)

    def test_context_changed_during_capture(self):
        def moved(roi):
            self.ctx['hwnd'] = 9
            return self.capture(roi)
        self.assertEqual(self.sample(capture=moved)['status'], 'CONTEXT_CHANGED')
        self.ctx = dict(self.app)
        self.advance()
        self.assertEqual(self.sample()['status'], 'BASELINE')

    def test_wrong_birth_or_dimensions(self):
        self.assertEqual(self.sample(process_started=lambda pid: 2)['status'], 'CONTEXT_CHANGED')
        self.advance()
        self.image = Image.new('RGB', (32, 32))
        self.assertEqual(self.sample()['status'], 'CAPTURE_UNAVAILABLE')
        self.assertIsNone(self.observer._baseline)

    def test_new_roi_has_no_prior(self):
        self.sample()
        self.advance()
        self.assertEqual(self.sample(roi=(1, 1, 65, 65))['status'], 'BASELINE')


if __name__ == '__main__':
    unittest.main()
