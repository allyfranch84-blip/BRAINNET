"""Production FHRR contract; run with the real repository dependencies."""
import unittest
from hyperdimensional import FHRRHyperdimensionalEngine
from visual_hypervector import VisualRelationIndex, audit_visual_relations
from test_visual_hypervector import graph


class ProductionVisualFHRRTest(unittest.TestCase):
    def test_real_engine_and_no_cleanup_registration(self):
        engine=FHRRHyperdimensionalEngine(dimension=10000)
        before=len(engine.cleanup_keys)
        receipt=audit_visual_relations(graph(),engine)
        self.assertEqual(receipt['dimension'],10000)
        self.assertEqual(receipt['bundle_payload_bytes'],80000)
        self.assertEqual(receipt['exact_recovered'],2)
        self.assertEqual(receipt['top1_exact_hits'],2)
        self.assertTrue(receipt['absent_query_rejected'])
        self.assertEqual(len(engine.cleanup_keys),before)
    def test_real_engine_direction(self):
        index=VisualRelationIndex(graph(),FHRRHyperdimensionalEngine(dimension=1024))
        self.assertEqual(index.query('a','recupera')['accepted'],['b'])
        self.assertEqual(index.query('b','recupera')['accepted'],[])
        self.assertEqual(index.query('c','recupera')['accepted'],[])
