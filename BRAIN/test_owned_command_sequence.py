import unittest
from owned_command_sequence import compile_sequence,execute_sequence
from own_cursor import own_cursor_intent

class OwnedSequenceTest(unittest.TestCase):
    def test_order_and_ellipsis(self):
        p=compile_sequence('Mova seu cursor para o monitor 2 e depois 100 pixels para cima e 50 para a esquerda')
        self.assertEqual(p['status'],'READY')
        self.assertEqual([(s['kind'],s.get('selector'),s.get('gesture'),s.get('distance')) for s in p['steps']],
                         [('monitor',2,None,None),('move',None,'cima',100),('move',None,'esquerda',50)])
    def test_typo_transposition_and_verb(self):
        self.assertEqual(own_cursor_intent('mova o mouse em qualque direção')['gesture'],'any')
        self.assertEqual(own_cursor_intent('mvoa seu mouse para cima')['gesture'],'cima')
        self.assertEqual(own_cursor_intent('mova seu mouse para dierita')['gesture'],'direita')
    def test_no_partial_parse(self):
        for text in ('mova seu cursor para cima e clique direito','mova seu cursor para cima e não mova para baixo',
                     'mova seu cursor para cima e depois 5000 pixels para baixo'):
            self.assertEqual(compile_sequence(text)['status'],'CLARIFICATION_REQUIRED')
        self.assertIsNone(compile_sequence('Como mover o cursor para cima e depois para baixo?'))
        self.assertIsNone(compile_sequence('Abra o Paint e depois desenhe um círculo'))
    def test_receipt_required(self):
        p=compile_sequence('mova seu cursor para cima e depois para baixo')
        calls=[]
        def run(step):
            calls.append(step)
            return {'status':'EFFECT_VERIFIED','reply':'ok','own_cursor':{'window_position_verified':True}}
        r=execute_sequence(p,run,lambda:None)
        self.assertEqual(r['completed_steps'],2)
        self.assertTrue(r['goal_verified'])
        calls.clear()
        def partial(step):
            calls.append(step)
            return {'status':'PARTIAL_EFFECT_VERIFIED','reply':'limite'}
        r=execute_sequence(p,partial,lambda:None)
        self.assertEqual(len(calls),1)
        self.assertFalse(r['goal_verified'])
        self.assertEqual(r['status'],'PARTIAL')
    def test_no_verified_position_stops(self):
        p=compile_sequence('mova seu cursor para cima e depois para baixo')
        r=execute_sequence(p,lambda s:{'status':'EFFECT_VERIFIED'},lambda:None)
        self.assertEqual(r['completed_steps'],0)
        self.assertFalse(r['goal_verified'])

if __name__=='__main__':
    unittest.main()
