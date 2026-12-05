"""Local SHA approval contract; no network or process actions."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from experimental_lifecycle import approved_update_sha


class UpdateApprovalTests(unittest.TestCase):
    def test_local_exact_sha_and_revocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {'LOCALAPPDATA': tmp}, clear=True):
                path = Path(tmp) / 'BRAINNET' / 'Supervisao' / 'approved-sha.txt'
                self.assertIsNone(approved_update_sha())
                path.parent.mkdir(parents=True)
                path.write_text('a' * 40, encoding='ascii')
                self.assertEqual(approved_update_sha(), 'a' * 40)
                path.write_text('latest', encoding='ascii')
                self.assertIsNone(approved_update_sha())
                path.unlink()
                self.assertIsNone(approved_update_sha())

    def test_explicit_environment_is_exact(self):
        with patch.dict(os.environ, {'BRAINNET_REVIEWED_GIT_SHA': 'b'*40}, clear=True):
            self.assertEqual(approved_update_sha(), 'b'*40)
        with patch.dict(os.environ, {'BRAINNET_REVIEWED_GIT_SHA': 'any'}, clear=True):
            self.assertIsNone(approved_update_sha())


if __name__ == '__main__':
    unittest.main()
