"""R02 contract tests; synthetic scene and recall double, never native capture."""
import unittest
from copy import deepcopy
from unittest.mock import Mock

from perceptual_concept_bridge import recall_perceived_kind


class PerceptualConceptBridgeTest(unittest.TestCase):
    def setUp(self):
        self.app = {'hwnd': 7, 'pid': 8, 'process_started': 1.0,
                    'window_rect': (0, 0, 100, 100)}
        self.scene = {'status': 'OBSERVED', 'scene': {
            'observation_id': 'obs', 'observed_at': 10,
            'app': dict(self.app), 'frame': {'window_rect': (0, 0, 100, 100)},
            'elements': [{'element_id': 'obs:0', 'role': 'button',
                          'name': 'private-label', 'evidence': [
                              {'source': 'UIA', 'role': 'button', 'name': 'private-label'}]}]}}
        self.recall = Mock(return_value={'scope': 'public', 'status': 'CANDIDATES',
                                         'candidates': [{'unit_id': 'unit1',
                                                         'facts_verified': False}]})

    def call(self, **overrides):
        args = dict(element_id='obs:0', observation_id='obs', current_app=self.app,
                    scope='public', recall=self.recall, context_authorized=True,
                    clock=lambda: 11)
        args.update(overrides)
        return recall_perceived_kind(self.scene, **args)

    def test_canonical_kind_recall_not_private_label(self):
        r = self.call()
        self.recall.assert_called_once_with('public', 'Button', role='subject', limit=8)
        self.assertEqual(r['status'], 'CANDIDATES')
        self.assertEqual(r['provenance']['sources'], ['UIA'])
        self.assertEqual(r['memory']['candidates'][0]['unit_id'], 'unit1')
        self.assertNotIn('private-label', repr(r))
        for k in ('identity_verified', 'facts_verified', 'action_authorized'):
            self.assertFalse(r[k])

    def test_no_authorization(self):
        self.assertEqual(self.call(context_authorized=False)['status'], 'AUTHORIZATION_REQUIRED')
        self.recall.assert_not_called()

    def test_stale_wrong_identity_geometry_or_id(self):
        for overrides in ({'clock': lambda: 16}, {'clock': lambda: 9},
                          {'current_app': {**self.app, 'process_started': 2}},
                          {'current_app': {**self.app, 'window_rect': (0, 0, 99, 99)}},
                          {'observation_id': 'other'}):
            with self.subTest(overrides=overrides):
                self.assertEqual(self.call(**overrides)['status'], 'CONTEXT_CHANGED')
        self.recall.assert_not_called()

    def test_conflicting_kinds(self):
        self.scene['scene']['elements'][0]['evidence'].append({'source': 'VISION', 'role': 'image'})
        self.assertEqual(self.call()['status'], 'AMBIGUOUS_KIND')
        self.recall.assert_not_called()

    def test_visual_only_is_hypothesis(self):
        self.scene['scene']['elements'][0]['evidence'][0]['source'] = 'VISION'
        r = self.call()
        self.assertEqual(r['provenance']['sources'], ['VISION'])
        self.assertEqual(r['provenance']['basis'], 'CATALOG_KIND_HYPOTHESIS')
        self.assertFalse(r['identity_verified'])

    def test_unknown_or_duplicate_element(self):
        e = self.scene['scene']['elements'][0]
        e['role'] = 'unrecognized'
        self.assertEqual(self.call()['status'], 'KIND_UNAVAILABLE')
        self.scene['scene']['elements'].append(deepcopy(e))
        self.assertEqual(self.call()['status'], 'ELEMENT_UNAVAILABLE')
        self.recall.assert_not_called()

    def test_no_match_truncated_error_and_wrong_scope(self):
        for status in ('NO_MATCH', 'TRUNCATED'):
            self.recall.return_value = {'scope': 'public', 'status': status}
            self.assertEqual(self.call()['status'], status)
        self.recall.return_value = {'scope': 'other', 'status': 'CANDIDATES'}
        self.assertEqual(self.call()['status'], 'MEMORY_UNAVAILABLE')
        self.recall.side_effect = RuntimeError('private error')
        r = self.call()
        self.assertEqual(r['status'], 'MEMORY_UNAVAILABLE')
        self.assertNotIn('private error', repr(r))

    def test_invalid_scope_and_budget(self):
        for kwargs in ({'scope': '../private'}, {'limit': 17}, {'limit': True}):
            with self.assertRaises(ValueError):
                self.call(**kwargs)
        self.recall.assert_not_called()


if __name__ == '__main__':
    unittest.main()
