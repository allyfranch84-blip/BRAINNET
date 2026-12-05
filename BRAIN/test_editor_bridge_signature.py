"""No heavy Kernel import: verify exposed signatures against PyWebView ABI."""
import ast
from pathlib import Path
import unittest

class EditorBridgeSignatureTests(unittest.TestCase):
    def test_editor_methods_do_not_shadow_js_arguments(self):
        tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
        bridge=next(node for node in tree.body if isinstance(node,ast.ClassDef) and node.name=='BrainnetBridge')
        for name in ('code_editor','editor_powershell'):
            method=next(node for node in bridge.body if isinstance(node,ast.FunctionDef) and node.name==name)
            self.assertEqual([arg.arg for arg in method.args.args],['self','operation','payload'])
            self.assertIsInstance(method.args.defaults[0],ast.Constant)
            self.assertIsNone(method.args.defaults[0].value)
