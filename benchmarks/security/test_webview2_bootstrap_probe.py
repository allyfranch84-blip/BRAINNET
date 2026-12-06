"""Offline tests for evidence collection and hook replacement, not WebView2."""
import json
import unittest
from unittest.mock import patch
from webview2_bootstrap_probe import HOOKS, ProbeEvidence, replace_probe_hooks, main


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.e = ProbeEvidence('http://127.0.0.1:5198/')

    def message(self, token, source=None):
        return self.e.receive(source or self.e.url, json.dumps({'fixture': token}))

    def test_only_issued_source_bound_token(self):
        token = self.e.issue()
        self.assertFalse(self.message(token, 'http://127.0.0.1:5197/'))
        self.assertFalse(self.message('unknown'))
        self.assertTrue(self.message(token))
        self.assertFalse(self.message(token))

    def test_malformed_message_denied(self):
        for raw in ('{', '[]', '{"fixture":[]}', 'x'*1025, None):
            self.assertFalse(self.e.receive(self.e.url, raw))

    def test_completion_requires_all_evidence(self):
        self.assertEqual(self.e.result()['status'], 'INCOMPLETE_NATIVE_PROBE')
        self.e.guard_installed = True
        self.assertTrue(self.message(self.e.issue()))
        self.e.blocked = True
        self.assertEqual(self.e.result()['status'], 'INCOMPLETE_NATIVE_PROBE')
        self.assertTrue(self.message(self.e.issue()))
        self.assertEqual(self.e.result()['status'], 'PASSED_NATIVE_PROBE')
        self.e.errors.append('fixture failure')
        self.assertEqual(self.e.result()['status'], 'INCOMPLETE_NATIVE_PROBE')

    def test_hook_replacement_and_restore_on_error(self):
        original = {name: lambda self: 'old' for name in HOOKS}
        replacement = {name: lambda self: 'new' for name in HOOKS}
        cls = type('FixtureBackend', (), original)
        with self.assertRaises(RuntimeError):
            with replace_probe_hooks(cls, replacement):
                for name in HOOKS:
                    self.assertEqual(getattr(cls(), name)(), 'new')
                raise RuntimeError('fixture failure')
        for name in HOOKS:
            self.assertIs(getattr(cls, name), original[name])

    def test_partial_replacement_rejected(self):
        cls = type('FixtureBackend', (), {name: lambda self: None for name in HOOKS})
        with self.assertRaises(ValueError):
            with replace_probe_hooks(cls, {HOOKS[0]: lambda self: None}):
                self.fail('partial replacement')

    def test_opt_in_required(self):
        with patch('sys.argv', ['probe']):
            self.assertEqual(main(), 2)

    def test_linux_cannot_start_native_probe(self):
        with patch('sys.argv', ['probe', '--run-native']), patch('sys.platform', 'linux'), patch('subprocess.run') as run:
            self.assertEqual(main(), 1)
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
