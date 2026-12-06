import json
import unittest
from unittest.mock import patch
from shell_bridge_ingress import ShellBridgeIngress, Admission

URL = 'http://127.0.0.1:5198/'


def message(method='read_fixture', args=None, request_id='id1'):
    return json.dumps([method, json.dumps([] if args is None else args), request_id])


class IngressTests(unittest.TestCase):
    def setUp(self):
        self.control = object()
        self.gate = ShellBridgeIngress(lambda url: url == URL, self.control,
                                      {'read_fixture': lambda a: a == []})
        self.doc = self.gate.begin_navigation(self.control, URL)

    def commit(self):
        self.assertTrue(self.gate.commit_document(self.control, self.doc, URL, verified_local_server=True))

    def admit(self, raw=None, control=None, doc=None, source=URL, current=URL):
        return self.gate.admit(self.control if control is None else control,
                               self.doc if doc is None else doc, source, current,
                               message() if raw is None else raw)

    def take(self, receipt):
        return self.gate.take(receipt, self.control, self.doc, URL, URL)

    def test_denied_until_verified_commit(self):
        self.assertIsNone(self.admit())
        self.assertFalse(self.gate.commit_document(self.control, self.doc, URL, verified_local_server=False))
        self.assertIsNone(self.admit())
        self.doc = self.gate.begin_navigation(self.control, URL)
        self.commit()
        self.assertIsNotNone(self.admit())

    def test_wrong_native_control_and_source(self):
        self.commit()
        self.assertIsNone(self.admit(control=object()))
        self.assertIsNone(self.admit(doc=object()))
        self.assertIsNone(self.admit(source='https://example.org/'))
        self.assertIsNone(self.admit(current='https://example.org/'))

    def test_allowlist_and_parameter_validation(self):
        self.commit()
        for raw in (message('unknown'), message('nested.method'), message('_private'),
                    message(args=[1]), message(request_id='bad"id')):
            self.assertIsNone(self.admit(raw))
        self.assertIsNotNone(self.admit())

    def test_malformed_and_duplicate_json_denied(self):
        self.commit()
        for raw in ('null', '{}', '["read_fixture"]', '[1,2,3]',
                    json.dumps(['read_fixture', '[{"x":1,"x":2}]', 'id1']),
                    json.dumps(['read_fixture', '[NaN]', 'id1'])):
            self.assertIsNone(self.admit(raw))

    def test_size_checked_before_decode(self):
        self.commit()
        with patch('shell_bridge_ingress._decode', side_effect=AssertionError('must not decode')) as decode:
            self.assertIsNone(self.admit('x' * 65537))
            self.assertIsNone(self.admit('é' * 32769))
            self.assertIsNone(self.admit(source='https://example.org/'))
            decode.assert_not_called()

    def test_one_shot_and_duplicate_denied(self):
        self.commit()
        receipt = self.admit()
        self.assertIsNone(self.admit())
        self.assertEqual(self.take(receipt), ('read_fixture', [], 'id1'))
        self.assertIsNone(self.take(receipt))
        self.assertIsNone(self.admit())

    def test_fabricated_receipt_denied(self):
        self.commit()
        real = self.admit()
        self.assertIsNone(self.take(Admission(real.method, real.arguments_json, real.request_id)))
        self.assertIsNotNone(self.take(real))

    def test_same_url_reload_invalidates_old_document(self):
        self.commit()
        old_doc, old_receipt = self.doc, self.admit()
        self.doc = self.gate.begin_navigation(self.control, URL)
        self.commit()
        self.assertIsNone(self.admit(doc=old_doc))
        self.assertIsNone(self.take(old_receipt))
        self.assertIsNotNone(self.admit())

    def test_bad_navigation_invalidates_queue(self):
        self.commit()
        receipt = self.admit()
        self.assertIsNone(self.gate.begin_navigation(self.control, 'https://example.org/'))
        self.assertIsNone(self.take(receipt))
        self.assertIsNone(self.admit())

    def test_close_terminal(self):
        self.commit()
        receipt = self.admit()
        self.gate.close()
        self.assertIsNone(self.take(receipt))
        self.assertIsNone(self.gate.begin_navigation(self.control, URL))
        self.assertIsNone(self.admit())

    def test_pending_and_replay_limits(self):
        self.commit()
        with patch('shell_bridge_ingress.MAX_PENDING', 1), patch('shell_bridge_ingress.MAX_IDS', 2):
            first = self.admit()
            self.assertIsNone(self.admit(message(request_id='id2')))
            self.assertIsNotNone(self.take(first))
            second = self.admit(message(request_id='id2'))
            self.assertIsNotNone(self.take(second))
            self.assertIsNone(self.admit(message(request_id='id3')))

    def test_duplicate_commit_invalidates(self):
        self.commit()
        receipt = self.admit()
        self.assertFalse(self.gate.commit_document(self.control, self.doc, URL, verified_local_server=True))
        self.assertIsNone(self.take(receipt))
        self.assertIsNone(self.admit())

    def test_schema_exception_fails_closed(self):
        def broken(_):
            raise RuntimeError('fixture')
        gate = ShellBridgeIngress(lambda u: u == URL, self.control, {'read_fixture': broken})
        doc = gate.begin_navigation(self.control, URL)
        self.assertTrue(gate.commit_document(self.control, doc, URL, verified_local_server=True))
        self.assertIsNone(gate.admit(self.control, doc, URL, URL, message()))


if __name__ == '__main__':
    unittest.main()
