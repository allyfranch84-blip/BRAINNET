import unittest
from native_editor_bridge import eligible,selection,lines

class EditorBoundaryTests(unittest.TestCase):
    def test_source_scope(self):
        for good in ('BRAIN/own_cursor.py','native/code_editor/src/lib.rs'):
            self.assertTrue(eligible(good))
        for bad in ('../BRAINNET.py','BRAIN/brainnet_config.json','BRAIN/token.py','BRAIN/nested/x.py','native/code_editor/target/x.rs'):
            self.assertFalse(eligible(bad))
    def test_utf8_crlf_offsets(self):
        raw='ação\r\nfim\n'.encode()
        self.assertEqual(selection(raw,2,2),(len('ação\r\n'.encode()),len(raw),b'fim\n'))
        self.assertEqual(lines(raw),['ação\r\n'.encode(),b'fim\n'])
        with self.assertRaises(ValueError):selection(raw,0,2)
