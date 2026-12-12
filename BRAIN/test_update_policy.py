from types import SimpleNamespace
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from update_policy import POLICY,automatic_updates_enabled,update_authorized

class UpdatePolicyTest(unittest.TestCase):
    def test_manual_default_and_persistent_opt_in(self):
        sha='a'*40
        with tempfile.TemporaryDirectory() as tmp:
            env={'LOCALAPPDATA':tmp,'BRAINNET_CONTROL_ALLOW_RESTART':'1',
                 'BRAINNET_CONTROL_RELOAD_PROTOCOL':'1'}
            # Clearing os.environ can drop empty Git config values on Windows.
            with patch('update_policy.os', SimpleNamespace(getenv=env.get)):
                self.assertFalse(automatic_updates_enabled())
                self.assertFalse(update_authorized(sha,None))
                self.assertTrue(update_authorized(sha,sha))
                path=Path(tmp)/'BRAINNET'/'Supervisao'/'automatic-update.txt'
                path.parent.mkdir(parents=True)
                path.write_text(POLICY,encoding='ascii')
                self.assertTrue(update_authorized(sha,None))
                self.assertFalse(update_authorized('main',None))
                path.unlink()
                self.assertFalse(update_authorized(sha,None))

    def test_requires_restart_and_reload_capability(self):
        with patch('update_policy.os', SimpleNamespace(getenv={}.get)):
            self.assertFalse(automatic_updates_enabled())

if __name__=='__main__':
    unittest.main()
