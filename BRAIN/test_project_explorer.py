import tempfile
from pathlib import Path
import unittest
from native_editor_bridge import list_directory,source

class ProjectExplorerTests(unittest.TestCase):
    def test_portable_root_and_nested_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'nova instalação';root.mkdir()
            (root/'src').mkdir();(root/'src'/'app.tsx').write_text('hello',encoding='utf-8')
            (root/'leia antes.md').write_text('docs',encoding='utf-8')
            (root/'node_modules').mkdir();(root/'.env').write_text('secret')
            r=list_directory(root=root)
            self.assertEqual(r['root'],str(root.resolve()))
            self.assertEqual([x['name'] for x in r['entries']],['src','leia antes.md'])
            self.assertEqual(source('src/app.tsx',root=root),b'hello')
            with self.assertRaises(ValueError):source('../other.py',root=root)
