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




class ObjectConceptBridgeTest(unittest.TestCase):
    def setUp(self):
        self.scene = {'status': 'OBSERVED_SAMPLE', 'monitor': 1, 'scene': {
            'observed_at': 10, 'detector_status': 'CANDIDATES',
            'candidates': [{'track': 1, 'source': 'YOLOX', 'kind': 'apple',
                            'score': .9, 'box': [0, 0, .5, .5]}]}}
        self.recall = Mock(return_value={'scope': 'public', 'status': 'CANDIDATES',
                                         'candidates': [{'unit_id': 'fruit'}]})

    def call(self, **overrides):
        from perceptual_concept_bridge import recall_revalidated_object
        args = dict(track=1, scope='public', recall=self.recall,
                    read_scene=lambda: deepcopy(self.scene),
                    check_active=lambda: True, scope_allowed=lambda s: s == 'public',
                    context_authorized=True, clock=lambda: 11)
        args.update(overrides)
        return recall_revalidated_object(**args)

    def test_attributed_read(self):
        result = self.call()
        self.recall.assert_called_once_with('public', 'apple', role='subject', limit=8)
        self.assertEqual(result['status'], 'CANDIDATES')
        self.assertTrue(result['context_rechecked'])
        self.assertFalse(result['identity_verified'])
        self.assertFalse(result['facts_verified'])
        self.assertFalse(result['action_authorized'])

    def test_no_match(self):
        self.recall.return_value = {'scope': 'public', 'status': 'NO_MATCH', 'candidates': []}
        self.assertEqual(self.call()['status'], 'NO_MATCH')

    def test_ambiguous_stale_and_unauthorized(self):
        self.assertEqual(self.call(context_authorized=False)['status'], 'AUTHORIZATION_REQUIRED')
        self.assertEqual(self.call(clock=lambda: 17)['status'], 'CONTEXT_CHANGED')
        self.scene['scene']['candidates'].append(deepcopy(self.scene['scene']['candidates'][0]))
        self.assertEqual(self.call()['status'], 'CONTEXT_CHANGED')
        self.recall.assert_not_called()

    def test_changed_during_recall(self):
        def change(*args, **kwargs):
            self.scene['scene']['observed_at'] = 11
            return {'scope': 'public', 'status': 'CANDIDATES'}
        self.recall.side_effect = change
        result = self.call()
        self.assertEqual(result['status'], 'CONTEXT_CHANGED')
        self.assertIsNone(result['memory'])
        self.assertIsNone(result['provenance'])

    def test_wrong_scope_and_low_score(self):
        self.recall.return_value = {'scope': 'other', 'status': 'CANDIDATES'}
        self.assertEqual(self.call()['status'], 'MEMORY_UNAVAILABLE')
        self.recall.reset_mock()
        self.scene['scene']['candidates'][0]['score'] = .1
        self.assertEqual(self.call()['status'], 'CONTEXT_CHANGED')
        self.recall.assert_not_called()


class TransientConceptWaveTest(unittest.TestCase):
    def test_scope_and_decay(self):
        import numpy as np
        from wave_scope import ScopedWaveField, indexed_task
        now = [10.]
        scoped = ScopedWaveField(clock=lambda: now[0])
        vector = np.ones(64, dtype=np.complex64)
        with scoped.transient_concept(vector, task_id='a') as field:
            self.assertIsNone(field)
        with indexed_task('a'):
            with scoped.transient_concept(vector, task_id='b') as field:
                self.assertIsNone(field)
            with scoped.transient_concept(vector, task_id='a') as field:
                self.assertIsNotNone(field)
                initial = np.linalg.norm(field.context_vector())
                now[0] += 2.
                later = np.linalg.norm(field.context_vector())
                self.assertGreater(initial, later)
                self.assertGreater(later, 0.)
                self.assertEqual(scoped.snapshot()['retained_fields'], 0)
            self.assertEqual(scoped.snapshot()['retained_fields'], 0)

    def test_reader_revoked_after_exit_and_wrong_scope(self):
        import numpy as np
        from wave_scope import ScopedWaveField, indexed_task
        scoped = ScopedWaveField(clock=lambda: 10.)
        vector = np.ones(64, dtype=np.complex64)
        with indexed_task('a'):
            with scoped.transient_concept(vector, task_id='a') as reader:
                self.assertIsNotNone(reader.context_vector())
                with indexed_task('b'):
                    self.assertIsNone(reader.context_vector())
                self.assertIsNotNone(reader.context_vector())
            self.assertIsNone(reader.context_vector())

    def test_reader_revoked_on_exception(self):
        import numpy as np
        from wave_scope import ScopedWaveField, indexed_task
        scoped = ScopedWaveField(clock=lambda: 10.)
        with indexed_task('a'):
            with self.assertRaisesRegex(RuntimeError, 'cancelled'):
                with scoped.transient_concept(np.ones(64, dtype=np.complex64), task_id='a') as reader:
                    self.assertIsNotNone(reader.context_vector())
                    raise RuntimeError('cancelled')
            self.assertIsNone(reader.context_vector())
        self.assertEqual(scoped.snapshot()['retained_fields'], 0)

    def test_wave_scores_distinguish_aligned_probes(self):
        import numpy as np
        from wave_scope import ScopedWaveField, indexed_task
        vector = np.ones(64, dtype=np.complex64)
        scoped = ScopedWaveField(clock=lambda: 10.)
        with indexed_task('a'):
            with scoped.transient_concept(vector, task_id='a') as field:
                context = field.context_vector()
                scores = [float(np.real(np.vdot(probe, context))) for probe in (-vector, vector)]
                self.assertGreater(scores[1], scores[0])
        self.assertEqual(scoped.snapshot()['retained_fields'], 0)


if __name__ == '__main__':
    unittest.main()
