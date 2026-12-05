import unittest
from editor_terminal import terminal

class TerminalTests(unittest.TestCase):
    def test_help(self):
        self.assertIn('cargo build',terminal('help')['output'])
    def test_no_shell_or_arbitrary_args(self):
        for cmd in ('git status & whoami','cargo test --all','powershell','git push','rm -rf .','python -c print(1)'):
            with self.assertRaises(ValueError):terminal(cmd)
