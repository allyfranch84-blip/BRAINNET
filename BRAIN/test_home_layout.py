import tempfile
from pathlib import Path
import unittest
from home_layout import preference,validate

class LayoutTests(unittest.TestCase):
    def test_persistence_and_reset(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'layout.json'
            self.assertEqual(preference(location=p),{})
            self.assertEqual(preference({'system':['settings','chat']},location=p),{'system':['settings','chat']})
            self.assertEqual(preference(location=p),{'system':['settings','chat']})
            self.assertEqual(preference({},location=p),{})
            self.assertEqual(preference(location=p),{})
    def test_invalid(self):
        for value in ({'system':['x','x']},{'unknown':[]},{'skills':[1]},{'system':['\n']}):
            with self.assertRaises(ValueError):validate(value)
