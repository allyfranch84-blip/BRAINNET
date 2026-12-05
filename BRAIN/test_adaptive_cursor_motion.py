import unittest
from own_cursor import own_cursor_intent,plan_desktop_motion,desktop_path

class AdaptiveCursorMotionTest(unittest.TestCase):
    rects=[(0,0,1920,1080),(1920,0,3520,900)]
    def test_typo_and_scope(self):
        self.assertEqual(own_cursor_intent('mova o mouse em qualque direção')['gesture'],'any')
        self.assertEqual(own_cursor_intent('mova seu mouse para a direit no desktop')['scope'],'desktop')
        self.assertIsNone(own_cursor_intent('não mova o mouse em qualque direção'))
        self.assertIsNone(own_cursor_intent('mova meu mouse em qualque direção'))
        self.assertIsNone(own_cursor_intent('clique em qualque direção'))
    def test_partial_movement(self):
        points,plan=plan_desktop_motion(self.rects,(2720,450),'cima',500)
        self.assertEqual(points[-1],(2720,0))
        self.assertEqual(plan['planned_px'],450)
        self.assertTrue(plan['limited_by_geometry'])
        with self.assertRaises(ValueError):
            desktop_path(self.rects,(2720,450),'cima',500)
    def test_no_motion_at_limit(self):
        points,plan=plan_desktop_motion(self.rects,(2720,0),'cima',500)
        self.assertEqual(points,[])
        self.assertEqual(plan['planned_px'],0)
    def test_no_jump_over_gap(self):
        points,plan=plan_desktop_motion([(0,0,100,100),(200,0,300,100)],(50,50),'direita',200)
        self.assertEqual(points[-1],(99,50))
        self.assertEqual(plan['planned_px'],49)
    def test_delegated_direction_prefers_full_movement(self):
        points,plan=plan_desktop_motion(self.rects,(3519,450),'any',100)
        self.assertEqual(plan['planned_px'],100)
        self.assertFalse(plan['limited_by_geometry'])

if __name__=='__main__':
    unittest.main()
