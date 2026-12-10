import hashlib
import unittest
import numpy as np
from visual_relations import compile_relation_map
from visual_hypervector import VisualRelationIndex, audit_visual_relations


class ReferenceFHRR:
    """Independent deterministic test double, not the production Kernel."""
    dim=1024
    def generate_vector(self,label):
        rng=np.random.default_rng(int.from_bytes(hashlib.sha256(label.encode()).digest()[:8],'little'))
        return np.exp(1j*rng.uniform(-np.pi,np.pi,self.dim)).astype(np.complex64)
    def bundle(self,vectors):
        return np.exp(1j*np.angle(np.sum(vectors,axis=0))).astype(np.complex64)


def graph(relations=None):
    return compile_relation_map({'type':'relation_map','title':'Exemplo',
        'nodes':[{'id':'a','label':'Memória'},{'id':'b','label':'Plano'},{'id':'c','label':'Teste'}],
        'relations':relations or [{'subject':'a','predicate':'recupera','object':'b'},
                      {'subject':'c','predicate':'avalia','object':'b'}]})[1]


class VisualFHRRTest(unittest.TestCase):
    def test_retrieval(self):
        index=VisualRelationIndex(graph(),ReferenceFHRR())
        result=index.query('a','recupera')
        self.assertEqual(result['ranking'][0][0],'b')
        self.assertEqual(result['accepted'],['b'])
        self.assertFalse(result['facts_verified'])
    def test_reverse_rejected(self):
        self.assertEqual(VisualRelationIndex(graph(),ReferenceFHRR()).query('b','recupera')['accepted'],[])
    def test_absent_predicate(self):
        self.assertEqual(VisualRelationIndex(graph(),ReferenceFHRR()).query('a','causa')['accepted'],[])
    def test_incidence(self):
        self.assertEqual(VisualRelationIndex(graph(),ReferenceFHRR()).query('c','recupera')['accepted'],[])
    def test_multiple_objects(self):
        g=graph([{'subject':'a','predicate':'recupera','object':'b'}, {'subject':'a','predicate':'recupera','object':'c'}])
        self.assertEqual(set(VisualRelationIndex(g,ReferenceFHRR()).query('a','recupera')['accepted']),{'b','c'})
    def test_candidate_limit(self):
        index=VisualRelationIndex(graph(),ReferenceFHRR())
        self.assertEqual(len(index.query('a','recupera',limit=1)['ranking']),1)
        with self.assertRaises(ValueError):index.query('a','recupera',limit=0)
    def test_determinism(self):
        g=graph(); a=VisualRelationIndex(g,ReferenceFHRR()); b=VisualRelationIndex(g,ReferenceFHRR())
        np.testing.assert_array_equal(a.bundle,b.bundle)
    def test_receipt(self):
        result=audit_visual_relations(graph(),ReferenceFHRR())
        self.assertEqual(result['relations'],2)
        self.assertEqual(result['top1_exact_hits'],2)
        self.assertEqual(result['exact_recovered'],2)
        self.assertEqual(result['bundle_payload_bytes'],8192)
        self.assertTrue(result['absent_query_rejected'])
        self.assertFalse(result['memory_written'])
    def test_bad_provenance(self):
        g=graph(); g['facts_verified']=True
        with self.assertRaises(ValueError):VisualRelationIndex(g,ReferenceFHRR())
    def test_budget_callback(self):
        def abort():raise TimeoutError('cancelled')
        with self.assertRaises(TimeoutError):audit_visual_relations(graph(),ReferenceFHRR(),check=abort)
    def test_bad_vector(self):
        class Bad(ReferenceFHRR):
            def generate_vector(self,label):return np.zeros(self.dim)
        with self.assertRaises(ValueError):VisualRelationIndex(graph(),Bad())


if __name__=='__main__':unittest.main()
