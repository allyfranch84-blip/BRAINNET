"""Synthetic native events only: no WebView2, sockets, bridge or real effects."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
from shell_origin_guard import ShellOriginGuard


class Signal:
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def fire(self, args):
        for handler in self.handlers:
            handler(None, args)
        return args


def make_core(source='about:blank'):
    return NS(Source=source, NavigationStarting=Signal(),
              FrameNavigationStarting=Signal(), NewWindowRequested=Signal(),
              LaunchingExternalUriScheme=Signal(), SourceChanged=Signal())


URL = 'http://127.0.0.1:5198'


class ShellOriginGuardTests(unittest.TestCase):
    def setUp(self):
        self.abort = Mock()
        self.core = make_core()
        self.guard = ShellOriginGuard(URL, self.abort).install(self.core)

    def nav(self, uri, cancel=False):
        return self.core.NavigationStarting.fire(NS(Uri=uri, Cancel=cancel)).Cancel

    def test_local_routes_reload_and_query(self):
        for uri in (URL, URL+'/', URL+'/chat?demo=1#section', URL+'/src/main.jsx'):
            self.assertFalse(self.nav(uri))
        self.abort.assert_not_called()

    def test_foreign_origins_denied(self):
        for uri in ('https://example.org/', 'http://localhost:5198/',
                    'http://127.0.0.1:5197/', 'https://127.0.0.1:5198/',
                    'file:///fixture', 'data:text/plain,fixture', 'about:blank',
                    'http://user@127.0.0.1:5198/', 'http://127.0.0.1:5198.example.org/',
                    URL+'\\fixture', '\t'+URL, URL+'\n', None):
            with self.subTest(uri=uri):
                self.assertTrue(self.nav(uri))
        self.abort.assert_not_called()

    def test_full_profile_exact_localhost(self):
        guard = ShellOriginGuard('http://localhost:5173', Mock())
        self.assertTrue(guard.allows('http://localhost:5173/chat'))
        self.assertFalse(guard.allows('http://127.0.0.1:5173/chat'))

    def test_config_rejects_nonlocal_or_nonroot(self):
        for url in ('https://example.org', 'http://localhost', 'http://localhost:80',
                    URL+'/chat', URL+'?x=1', URL+'#fragment', 'http://u@localhost:5173'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ShellOriginGuard(url, self.abort)

    def test_never_overrides_prior_cancellation(self):
        self.assertTrue(self.nav(URL, True))

    def test_frames_popups_external_protocols_blocked(self):
        for uri in (URL, 'https://example.org/', 'about:blank'):
            self.assertTrue(self.core.FrameNavigationStarting.fire(NS(Uri=uri, Cancel=False)).Cancel)
            self.assertTrue(self.core.NewWindowRequested.fire(NS(Uri=uri, Handled=False)).Handled)
            self.assertTrue(self.core.LaunchingExternalUriScheme.fire(NS(Uri=uri, Cancel=False)).Cancel)

    def test_initial_blank_then_local_source(self):
        self.core.SourceChanged.fire(NS())
        self.assertFalse(self.nav(URL))
        self.core.Source = URL+'/chat'
        self.core.SourceChanged.fire(NS())
        self.abort.assert_not_called()

    def test_unexpected_source_trips_once_and_never_reopens(self):
        self.assertFalse(self.nav(URL))
        self.core.Source = 'https://example.org/'
        self.core.SourceChanged.fire(NS())
        self.core.SourceChanged.fire(NS())
        self.abort.assert_called_once_with('SHELL_SOURCE_CHANGED')
        self.assertTrue(self.guard.failed)
        self.assertTrue(self.nav(URL))

    def test_blank_after_navigation_is_not_trusted(self):
        self.assertFalse(self.nav(URL))
        self.core.SourceChanged.fire(NS())
        self.assertTrue(self.guard.failed)
        self.abort.assert_called_once()

    def test_late_install_aborts(self):
        abort = Mock()
        guard = ShellOriginGuard(URL, abort)
        with self.assertRaises(RuntimeError):
            guard.install(make_core(URL))
        self.assertTrue(guard.failed)
        abort.assert_called_once_with('SHELL_GUARD_INSTALL_FAILED')

    def test_reinstall_aborts_without_duplicate_handlers(self):
        with self.assertRaises(RuntimeError):
            self.guard.install(self.core)
        self.assertTrue(self.guard.failed)
        self.abort.assert_called_once_with('SHELL_GUARD_INSTALL_FAILED')
        self.assertEqual(len(self.core.NavigationStarting.handlers), 1)
        self.assertTrue(self.nav(URL))

    def test_partial_install_aborts(self):
        core = make_core()
        del core.FrameNavigationStarting
        abort = Mock()
        guard = ShellOriginGuard(URL, abort)
        with self.assertRaises(AttributeError):
            guard.install(core)
        self.assertTrue(guard.failed)
        abort.assert_called_once_with('SHELL_GUARD_INSTALL_FAILED')
        self.assertTrue(core.NavigationStarting.fire(NS(Uri=URL, Cancel=False)).Cancel)


if __name__ == '__main__':
    unittest.main()
