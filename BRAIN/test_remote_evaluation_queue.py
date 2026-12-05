import threading
import time
import unittest
from types import SimpleNamespace
from remote_evaluation import RemoteEvaluation,valid_batch

def batch(bid='a',shared=True):
    return {'batch_id':bid*32,'dialogue_id':'d'*32,'shared_context':shared,
            'items':[{'trial_id':c*32,'mode':'chat','text':question} for c,question in
                     [('b','Qual a massa da Terra?'),('c','Revise a resposta anterior.')]]}

class QueueTests(unittest.TestCase):
    def wait(self,lab):
        end=time.monotonic()+3
        while lab.active() and time.monotonic()<end:time.sleep(.005)
        self.assertFalse(lab.active())
    def test_fifo_and_context(self):
        gate=threading.Event();entered=threading.Event();prompts=[]
        def infer(model,prompt,**kwargs):
            prompts.append(prompt);entered.set();gate.wait(2)
            return SimpleNamespace(text='Resposta fictícia.',output_tokens=4,input_tokens=10,finish_reason='stop')
        lab=RemoteEvaluation(lambda:'test',infer)
        b=batch()
        self.assertEqual(lab.submit_batch(b)['accepted'],2)
        self.assertTrue(entered.wait(1))
        self.assertEqual(lab.result('c'*32)['status'],'QUEUED')
        self.assertEqual(lab.submit_batch(b)['status'],'DUPLICATE_BATCH')
        gate.set();self.wait(lab)
        r=lab.batch_result(b['batch_id'])
        self.assertEqual(r['finished'],2)
        self.assertEqual([x['trial_id'] for x in r['results']],['b'*32,'c'*32])
        self.assertIn('Resposta fictícia.',prompts[1])
        self.assertIn('queue_wait_ms',r['results'][1])
    def test_independent_questions(self):
        prompts=[]
        def infer(model,prompt,**kwargs):
            prompts.append(prompt)
            return SimpleNamespace(text='Resposta fictícia.',output_tokens=4,input_tokens=10,finish_reason='stop')
        lab=RemoteEvaluation(lambda:'test',infer)
        lab.submit_batch(batch(shared=False));self.wait(lab)
        self.assertNotIn('Resposta fictícia.',prompts[1])
    def test_atomic_invalid(self):
        lab=RemoteEvaluation(lambda:'test')
        b=batch();b['items'][1]['mode']='shell'
        self.assertFalse(valid_batch(b))
        self.assertEqual(lab.submit_batch(b)['status'],'INVALID_REQUEST')
        self.assertEqual(lab.result('b'*32)['status'],'UNKNOWN_TRIAL')
    def test_duplicate_trial_rejects_entire_batch(self):
        lab=RemoteEvaluation(lambda:'test')
        b=batch()
        b['items']=[{'trial_id':'b'*32,'mode':'interpret','text':'Mova seu cursor para cima'}]
        lab.submit_batch(b);self.wait(lab)
        again=batch(bid='e')
        self.assertEqual(lab.submit_batch(again)['status'],'DUPLICATE_TRIAL')
        self.assertEqual(lab.result('c'*32)['status'],'UNKNOWN_TRIAL')
