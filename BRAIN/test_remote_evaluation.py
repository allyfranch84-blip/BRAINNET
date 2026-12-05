import unittest
import time
from types import SimpleNamespace
from remote_evaluation import RemoteEvaluation,valid_submission,interpretation

class EvaluationTests(unittest.TestCase):
    def request(self,mode='chat',trial='a',text='Qual é a diferença entre massa e peso?'):
        return {'trial_id':trial*32,'dialogue_id':'b'*32,'mode':mode,'text':text}
    def wait(self,bench,request):
        bench.submit(request)
        end=time.monotonic()+2
        while bench.active() and time.monotonic()<end:time.sleep(.005)
        return bench.result(request['trial_id'])
    def test_isolated_two_turns(self):
        prompts=[]
        def infer(model,prompt,**kwargs):
            prompts.append(prompt)
            return SimpleNamespace(text='Resposta sintética.',output_tokens=4,input_tokens=10,finish_reason='stop')
        bench=RemoteEvaluation(lambda:'test',infer)
        first=self.wait(bench,self.request())
        second=self.wait(bench,self.request(trial='c',text='Revise sua resposta anterior.'))
        self.assertEqual(first['status'],'COMPLETED')
        self.assertEqual(second['status'],'COMPLETED')
        self.assertIn('Resposta sintética.',prompts[1])
        self.assertFalse(second['executed_actions'])
        self.assertEqual(bench.submit(self.request())['status'],'DUPLICATE_TRIAL')
    def test_dry_run_no_inference(self):
        bench=RemoteEvaluation(lambda:None,lambda *a,**k:self.fail('Inference not allowed'))
        result=self.wait(bench,self.request('interpret',text='Mova seu cursor para cima e depois para baixo'))
        self.assertEqual(result['interpretation']['route'],'OWNED_SEQUENCE')
        self.assertFalse(result['executed_actions'])
    def test_invalid_fields(self):
        self.assertFalse(valid_submission(self.request(mode='shell')))
        self.assertFalse(valid_submission(self.request(text='x'*281)))
        self.assertFalse(valid_submission(self.request(trial='!')))
