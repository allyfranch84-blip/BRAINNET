import unittest
from native_editor_bridge import eligible,selection,lines

class EditorBoundaryTests(unittest.TestCase):
    def test_source_scope(self):
        for good in ('BRAIN/own_cursor.py','native/code_editor/src/lib.rs','INTERFACE DE USUARIO/project/src/App.tsx','leia antes.md','BRAIN/nested/x.py'):
            self.assertTrue(eligible(good))
        for bad in ('../BRAINNET.py','BRAIN/brainnet_config.json','BRAIN/token.py','BRAIN/.env','native/code_editor/target/x.rs','BRAIN/../x.py','A:/other.py'):
            self.assertFalse(eligible(bad))
    def test_utf8_crlf_offsets(self):
        raw='ação\r\nfim\n'.encode()
        self.assertEqual(selection(raw,2,2),(len('ação\r\n'.encode()),len(raw),b'fim\n'))
        self.assertEqual(lines(raw),['ação\r\n'.encode(),b'fim\n'])
        with self.assertRaises(ValueError):selection(raw,0,2)
