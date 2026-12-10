import math
import unittest
from visual_primitives import expand_visual_macro, macro_schemas

class VisualMacrosTest(unittest.TestCase):
    def test_polygon_closed(self):
        rows=expand_visual_macro(dict(kind='polygon',color='blue',points=[[10,10],[40,10],[40,40]]))
        self.assertEqual(len(rows),3)
        self.assertEqual(rows[-1][3:5],rows[0][1:3])
    def test_polyline_open(self):
        rows=expand_visual_macro(dict(kind='polyline',color='ink',points=[[10,10],[40,10],[40,40]]))
        self.assertEqual(len(rows),2)
        self.assertNotEqual(rows[-1][3:5],rows[0][1:3])
    def test_wave(self):
        shape=dict(kind='wave',color='teal',x=100,y=350,width=800,amplitude=100,cycles=1,phase=0,segments=16)
        rows=expand_visual_macro(shape)
        self.assertEqual(len(rows),16)
        self.assertAlmostEqual(rows[3][4],250)
        self.assertAlmostEqual(rows[11][4],450)
        self.assertAlmostEqual(rows[-1][3],900)
        self.assertAlmostEqual(rows[-1][4],350)
        self.assertEqual(rows,expand_visual_macro(shape))
    def test_arc(self):
        rows=expand_visual_macro(dict(kind='arc',color='blue',center=[500,350],radius=100,start=0,sweep=90,segments=8))
        self.assertEqual(rows[0][1:3],[600,350])
        self.assertAlmostEqual(rows[-1][3],500)
        self.assertAlmostEqual(rows[-1][4],450)
        for row in rows:
            self.assertAlmostEqual(math.hypot(row[1]-500,row[2]-350),100)
    def test_reject_extra_fields(self):
        with self.assertRaises(ValueError): expand_visual_macro(dict(kind='polyline',color='blue',points=[[1,1],[2,2]],script='x'))
    def test_reject_invalid(self):
        for points in ([[1,1],[1,1]],[[1,1],[2,701]],[[1,1],[float('nan'),2]],[[True,1],[2,2]],[[1,1]]):
            with self.subTest(points=points), self.assertRaises(ValueError):
                expand_visual_macro(dict(kind='polyline',color='blue',points=points))
    def test_degenerate_polygon(self):
        with self.assertRaises(ValueError): expand_visual_macro(dict(kind='polygon',color='blue',points=[[1,1],[2,2],[3,3]]))
    def test_reject_wave_under_sampling(self):
        with self.assertRaises(ValueError): expand_visual_macro(dict(kind='wave',color='blue',x=10,y=350,width=100,amplitude=20,cycles=4,phase=0,segments=8))
    def test_reject_oversized_arc(self):
        with self.assertRaises(ValueError): expand_visual_macro(dict(kind='arc',color='blue',center=[10,10],radius=100,start=0,sweep=90,segments=8))
    def test_schema(self):
        self.assertEqual([s['properties']['kind']['enum'][0] for s in macro_schemas()],['polyline','polygon','arc','wave'])

if __name__=='__main__': unittest.main()
