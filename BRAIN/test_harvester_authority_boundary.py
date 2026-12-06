"""Regression of actual harvester methods; network, memory and motor mocked."""
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from autonomous_harvester import AutonomousHarvester


class HarvesterAuthorityBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Mock()
        self.bridge.extension_connected = True
        self.trajectory = Mock()
        self.governance = Mock()
        self.governance.get_ram_metrics.return_value = NS(percent_used=20)
        self.governance.get_cpu_metrics.return_value = NS(total_usage_pct=10)
        self.harvester = AutonomousHarvester(Mock(), self.governance, self.bridge,
                                              self.trajectory, NS(loop=Mock()))
        self.evidence = {'text_excerpt': 'fixture ' * 12, 'title': 'fixture',
                         'url': 'https://example.org/'}

    def tearDown(self):
        self.trajectory.assert_not_called()
        self.assertEqual(self.trajectory.mock_calls, [])
        self.bridge.ensure_preferred_browser.assert_not_called()
        self.bridge.deep_search_and_optionally_open_link.assert_not_called()

    def test_batch_primary_source_has_no_motor_fallback(self):
        with patch.object(AutonomousHarvester, '_buscar_wikipedia_api', return_value=self.evidence), \
             patch.object(AutonomousHarvester, '_buscar_duckduckgo_http') as fallback, \
             patch('autonomous_harvester.time.sleep'):
            self.assertEqual(self.harvester.harvest_batch(['fixture']), 1)
        fallback.assert_not_called()
        self.bridge.memorize_in_hyperdimension.assert_called_once()

    def test_batch_http_fallback_never_opens_browser(self):
        with patch.object(AutonomousHarvester, '_buscar_wikipedia_api', return_value=None), \
             patch.object(AutonomousHarvester, '_buscar_duckduckgo_http', return_value=self.evidence) as fallback, \
             patch('autonomous_harvester.time.sleep'):
            self.assertEqual(self.harvester.harvest_batch(['fixture']), 1)
        fallback.assert_called_once_with('fixture')
        self.bridge.memorize_in_hyperdimension.assert_called_once()

    def test_batch_no_evidence_no_memory_write(self):
        with patch.object(AutonomousHarvester, '_buscar_wikipedia_api', return_value=None), \
             patch.object(AutonomousHarvester, '_buscar_duckduckgo_http', return_value={}), \
             patch('autonomous_harvester.time.sleep'):
            self.assertEqual(self.harvester.harvest_batch(['fixture']), 0)
        self.bridge.memorize_in_hyperdimension.assert_not_called()

    def test_background_loop_abstains_even_if_extension_claims_connected(self):
        self.harvester.is_active = True
        def stop(_):
            self.harvester.is_active = False
        with patch.object(AutonomousHarvester, '_obter_termos_pendentes', return_value=['fixture']), \
             patch.object(AutonomousHarvester, '_buscar_wikipedia_api', return_value=None), \
             patch.object(AutonomousHarvester, '_buscar_duckduckgo_http', return_value=self.evidence) as fallback, \
             patch('autonomous_harvester.time.sleep', side_effect=stop):
            self.harvester._harvest_loop()
        fallback.assert_not_called()
        self.bridge.memorize_in_hyperdimension.assert_not_called()

    def test_resource_budget_still_blocks_batch(self):
        self.governance.get_ram_metrics.return_value = NS(percent_used=90)
        with patch.object(AutonomousHarvester, '_buscar_wikipedia_api') as primary:
            self.assertEqual(self.harvester.harvest_batch(['fixture']), 0)
        primary.assert_not_called()
        self.bridge.memorize_in_hyperdimension.assert_not_called()


if __name__ == '__main__':
    unittest.main()
