import unittest
from monitor_navigation import plan_owned_cursor_test
from own_cursor import contains

class TwoMonitorTest(unittest.TestCase):
    def setUp(self):
        self.monitors=[{'id':r'\\.\DISPLAY1','rect':(0,0,1920,1080),'primary':True},
                       {'id':r'\\.\DISPLAY2','rect':(1920,0,3520,900),'primary':False}]

    def test_explicit_monitor_from_other_screen(self):
        for selector,position in ((1,(2100,400)),(2,(500,400))):
            points,target=plan_owned_cursor_test(self.monitors,position,selector)
            self.assertEqual(target,self.monitors[selector-1])
            self.assertTrue(all(contains(target['rect'],point) for point in points))
            self.assertEqual(sum(abs(a-b) for a,b in zip(points[0],points[-1])),100)

    def test_invalid_monitor(self):
        for selector in (True,0,3,'1',None):
            with self.assertRaises(ValueError):
                plan_owned_cursor_test(self.monitors,None,selector)

    def test_legacy_default(self):
        _,target=plan_owned_cursor_test(self.monitors,None)
        self.assertEqual(target,self.monitors[1])

if __name__=='__main__':
    unittest.main()
