import copy
import hashlib
import json
import unittest
import numpy as np
from visual_geometry import normalized_geometry, compare_geometry, compare_geometry_command


class ReferenceFHRR:
    dim=1024
    def generate_vector(self,label):
        rng=np.random.default_rng(int.from_bytes(hashlib.sha256(label.encode()).digest()[:8],'little'))
        return np.exp(1j*rng.uniform(-np.pi,np.pi,self.dim)).astype(np.complex64)


def scene():
    return {'version':1,'type':'scene','title':'A','shapes':[
        ['rect',10,20,40,60,'blue'],['arrow',50,50,100,90,'gray'],
        ['curve',100,90,130,40,160,100,'teal']]}


def transformed():
    return {'version':1,'type':'scene','title':'B','shapes':[
        ['rect',120,90,80,120,'green'],['arrow',200,150,300,230,'red'],
        ['curve',300,230,360,130,420,250,'ink'],['text',10,20,'label','ink',14]]}


class GeometryTest(unittest.TestCase):
    def compare(self,a,b):return compare_geometry(a,b,ReferenceFHRR())
    def test_invariance(self):
        self.assertEqual(normalized_geometry(scene()),normalized_geometry(transformed()))
        r=self.compare(scene(),transformed())
        self.assertTrue(r['normalized_match']);self.assertAlmostEqual(r['similarity'],1,places=6)
    def test_reversed_arrow(self):
        b=scene();b['shapes'][1]=['arrow',100,90,50,50,'gray']
        self.assertFalse(self.compare(scene(),b)['normalized_match'])
    def test_nonuniform_scale(self):
        b=transformed();b['shapes'][0][3]+=1
        self.assertFalse(self.compare(scene(),b)['normalized_match'])
    def test_type(self):
        b=scene();b['shapes'][0][0]='ellipse'
        self.assertFalse(self.compare(scene(),b)['normalized_match'])
    def test_layer_order(self):
        b=scene();b['shapes'].reverse()
        self.assertFalse(self.compare(scene(),b)['normalized_match'])
    def test_invisible(self):
        b=scene();b['shapes'].append(['rect',200,200,50,50,'none'])
        self.assertTrue(self.compare(scene(),b)['normalized_match'])
    def test_collision_gate(self):
        class Same(ReferenceFHRR):
            def generate_vector(self,label):return np.ones(self.dim,dtype=np.complex64)
        b=scene();b['shapes'][0][0]='ellipse'
        r=compare_geometry(scene(),b,Same())
        self.assertEqual(r['similarity'],1);self.assertFalse(r['normalized_match'])
    def test_no_mutation_and_receipt(self):
        a=scene();before=copy.deepcopy(a);r=self.compare(a,a)
        self.assertEqual(a,before);self.assertFalse(r['facts_verified']);self.assertFalse(r['memory_written'])
        self.assertEqual(r['bundle_payload_bytes'],16384)
    def test_invalid_and_degenerate(self):
        b=scene();b['shapes']=[['line',1,1,1,1,'blue']]
        with self.assertRaises(ValueError):self.compare(scene(),b)
        b=scene();b['shapes'][0][1]=float('nan')
        with self.assertRaises(ValueError):self.compare(scene(),b)
    def test_cancel(self):
        def stop():raise TimeoutError('cancelled')
        with self.assertRaises(TimeoutError):compare_geometry(scene(),scene(),ReferenceFHRR(),check=stop)

    def test_explicit_command(self):
        cmd='/visual comparar '+json.dumps({'first':scene(),'second':transformed()})
        self.assertTrue(compare_geometry_command(cmd,ReferenceFHRR())['normalized_match'])
    def test_reject_invalid_command(self):
        for cmd in ('/visual comparar','/visual comparar broken','/visual comparar {}','/visual comparar '+ ' '*24000):
            with self.subTest(cmd=cmd[:40]),self.assertRaises(ValueError):
                compare_geometry_command(cmd,ReferenceFHRR())


if __name__=='__main__':unittest.main()
