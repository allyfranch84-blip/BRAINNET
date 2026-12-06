import unittest
from baseline_metrics import InvalidReceipt, measure_terminal


class BaselineTests(unittest.TestCase):
    def test_numeric_fixture(self):
        r = measure_terminal({'done': True, 'eval_count': 563,
                              'eval_duration': 27629110000,
                              'total_duration': 28116675300,
                              'load_duration': 9117200})
        self.assertAlmostEqual(r['generation_tokens_per_s'], 20.38, places=2)
        self.assertAlmostEqual(r['end_to_end_tokens_per_s'], 20.02, places=2)
        self.assertIsNone(r['ttft_ns'])
        self.assertIsNone(r['speculative_acceptance'])

    def test_missing_and_zero(self):
        self.assertIsNone(measure_terminal({'done': True})['generation_tokens_per_s'])
        self.assertIsNone(measure_terminal({'done': True, 'eval_count': 1, 'eval_duration': 0})['generation_tokens_per_s'])
        self.assertEqual(measure_terminal({'done': True, 'eval_count': 0, 'eval_duration': 1})['generation_tokens_per_s'], 0)

    def test_invalid_counts(self):
        for value in (True, -1, 1.5, '12'):
            with self.subTest(value=value), self.assertRaises(InvalidReceipt):
                measure_terminal({'done': True, 'eval_count': value})

    def test_incomplete_or_error(self):
        for receipt in (None, {}, {'done': False}, {'done': 1}, {'done': True, 'error': 'failure'}):
            with self.subTest(receipt=receipt), self.assertRaises(InvalidReceipt):
                measure_terminal(receipt)

    def test_invalid_duration(self):
        with self.assertRaises(InvalidReceipt):
            measure_terminal({'done': True, 'total_duration': 10, 'eval_duration': 11})

    def test_content_not_retained(self):
        receipt = measure_terminal({'done': True, 'response': 'private', 'context': [1, 2], 'thinking': 'private'})
        self.assertNotIn('private', str(receipt))
        self.assertNotIn('context', receipt)


if __name__ == '__main__':
    unittest.main()
