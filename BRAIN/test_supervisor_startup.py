"""Read-only configuration regression; no network, GUI or Kernel startup."""
import os
import unittest
from unittest.mock import patch

from remote_supervisor import worker_settings, start_worker


class SupervisorStartupTests(unittest.TestCase):
    def test_disabled_or_unpaired_never_launches_worker(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(worker_settings())
            self.assertIsNone(start_worker(None))
        with patch.dict(os.environ, {'BRAINNET_CONTROL_ENABLED': '1'}, clear=True):
            self.assertIsNone(worker_settings())
            self.assertIsNone(start_worker(None))

    def test_validated_settings_without_starting_thread(self):
        env = {'BRAINNET_CONTROL_ENABLED': '1',
               'BRAINNET_CONTROL_TOKEN': 'test-only',
               'BRAINNET_CONTROL_SESSION': 'test-session-12345678',
               'BRAINNET_CONTROL_ISSUE': '1',
               'BRAINNET_CONTROL_AUTHOR_ID': '123',
               'BRAINNET_CONTROL_INTERVAL': '15'}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(worker_settings(),
                             ('test-only', 'test-session-12345678', 1, 123, 15))
        with patch.dict(os.environ, {**env, 'BRAINNET_CONTROL_INTERVAL': '1'}, clear=True):
            self.assertIsNone(worker_settings())


if __name__ == '__main__':
    unittest.main()
