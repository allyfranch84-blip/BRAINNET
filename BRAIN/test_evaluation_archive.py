import tempfile
import unittest
from pathlib import Path
from evaluation_archive import EvaluationArchive

class ArchiveTests(unittest.TestCase):
    def test_persistence_idempotence(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'evaluation.sqlite3'
            a=EvaluationArchive(path)
            items=[{'trial_id':'a'*32,'mode':'chat','text':'Pergunta sintética'}]
            a.add(items,'b'*32,'c'*32,False)
            receipt={'trial_id':'a'*32,'mode':'chat','status':'COMPLETED','reply':'Resposta','elapsed_ms':10}
            self.assertTrue(a.update(receipt))
            b=EvaluationArchive(path)
            b.add(items,'b'*32,'c'*32,False)
            b.interrupt_pending()
            self.assertEqual(b.load('b'*32,'c'*32)[0]['receipt'],receipt)
            self.assertFalse(b.update({**receipt,'reply':'Outro texto'}))
    def test_interrupted_not_replayed(self):
        with tempfile.TemporaryDirectory() as d:
            a=EvaluationArchive(Path(d)/'a.sqlite3')
            a.add([{'trial_id':'a'*32,'mode':'interpret','text':'teste'}],'b'*32,None,True)
            a.interrupt_pending()
            self.assertEqual(a.load('b'*32,None)[0]['receipt']['status'],'INTERRUPTED')
