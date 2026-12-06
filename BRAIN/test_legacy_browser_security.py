"""Offline containment tests. No real DB, browser, network, or motor."""
import queue
import unittest
from unittest.mock import Mock, patch
from browser_bridge import BrowserDeepBridge


class LegacyBridgeSecurityTests(unittest.TestCase):
    def setUp(self):
        self.resolver = Mock()
        self.effector = Mock()
        with patch.object(BrowserDeepBridge, "_init_db"), patch.object(
                BrowserDeepBridge, "_start_server", side_effect=AssertionError("no listener")) as start:
            self.bridge = BrowserDeepBridge(Mock(), self.resolver, self.effector)
        start.assert_not_called()

    def tearDown(self):
        self.resolver.assert_not_called()
        self.assertEqual(self.resolver.mock_calls, [])
        self.assertEqual(self.effector.mock_calls, [])

    def test_transport_cannot_start(self):
        with self.assertRaises(PermissionError):
            self.bridge._start_server()

    def test_heartbeat_cannot_authorize(self):
        self.bridge._last_heartbeat = float("inf")
        self.assertFalse(self.bridge.extension_connected)

    def test_queue_not_dispatched(self):
        self.bridge._cmd_queue.put({"id": "fixture"})
        with self.assertRaises(queue.Empty):
            self.bridge._next_active_command(0)
        self.assertEqual(self.bridge._cmd_queue.qsize(), 1)

    def test_command_not_enqueued(self):
        result = self.bridge.send_command("fixture")
        self.assertEqual(result["status"], "LEGACY_BRIDGE_DISABLED")
        self.assertFalse(result["ok"])
        self.assertTrue(self.bridge._cmd_queue.empty())
        self.assertEqual(self.bridge._pending_results, {})

    def test_no_implicit_application_launch(self):
        self.assertEqual(self.bridge.ensure_preferred_browser(), "UNAVAILABLE")

    def test_no_research_or_physical_fallback(self):
        with patch("ctypes.windll", create=True) as win:
            for call in (
                    lambda: self.bridge.deep_search_and_optionally_open_link("fixture", 1),
                    lambda: self.bridge.deep_multi_tab_research("fixture"),
                    lambda: self.bridge.open_cached_nth_link(1, True),
                    lambda: self.bridge.control_video_or_click_hitbox(physical_click=True),
                    lambda: self.bridge.close_research_tabs([1]),
                    lambda: self.bridge._close_research_tabs_keyboard([1])):
                with self.subTest(call=call):
                    result = call()
                    self.assertFalse(result["ok"])
                    self.assertEqual(result["status"], "LEGACY_BRIDGE_DISABLED")
            self.assertEqual(win.mock_calls, [])

    def test_legacy_direct_fetch_disabled(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("no network")) as request:
            self.assertEqual(self.bridge._extract_youtube_transcript("https://example.org/"), "")
            request.assert_not_called()

    def test_offline_excerpt_still_works(self):
        self.assertEqual(self.bridge._clean_excerpt("<p>fixture</p>"), "fixture")


if __name__ == "__main__":
    unittest.main()
