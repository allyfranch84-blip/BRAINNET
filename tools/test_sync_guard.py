import unittest
from sync_guard import can_claim, overlaps
class TestSync(unittest.TestCase):
    def setUp(self):
        self.s={'paused':False,'mode':'ACTIVE','agents':{'A':{'status':'ACTIVE'},'B':{'status':'ACTIVE'}},'tasks':{'a':{'owner':'A','status':'READY'},'b':{'owner':'B','status':'READY'}},'reservations':{'a':{'paths':['BRAIN/Router.py']}},'resources':{'codex':'a','rx580':None}}
    def test_conflict(self): self.assertFalse(can_claim(self.s,'B','b',['brain/router.py'])[0])
    def test_directory(self): self.assertTrue(overlaps('BRAIN','brain/router.py'))
    def test_independent(self): self.assertTrue(can_claim(self.s,'B','b',['docs/notes.md'])[0])
    def test_resource(self): self.assertFalse(can_claim(self.s,'B','b',['docs/n.md'],['codex'])[0])
    def test_dependency(self):
        self.s['tasks']['b']['depends_on']=['a']; self.assertFalse(can_claim(self.s,'B','b',['docs/n.md'])[0])
    def test_operational_dependency(self):
        self.s['tasks']['a']['status']='INTEGRATED'; self.s['tasks']['b']['depends_on_operational']=['a']; self.assertFalse(can_claim(self.s,'B','b',['docs/n.md'])[0])
    def test_pause(self):
        self.s['paused']=True; self.assertFalse(can_claim(self.s,'B','b',['docs/n.md'])[0])
    def test_owner(self): self.assertFalse(can_claim(self.s,'B','a',['docs/n.md'])[0])
    def test_invalid(self): self.assertFalse(can_claim(self.s,'B','b',['../outside'])[0])
    def test_resume(self): self.assertTrue(can_claim(self.s,'A','a',['BRAIN/router.py'],['codex'])[0])
if __name__=='__main__': unittest.main()
