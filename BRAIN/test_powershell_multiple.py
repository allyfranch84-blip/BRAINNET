import unittest
from unittest.mock import patch
import powershell_session as shell

class FakeSession:
    counter=0
    def __init__(self,exe,root):
        type(self).counter+=1
        self.id=str(self.counter); self.root=str(root); self.mode='PIPE'; self.closed=False
    def close(self):self.closed=True

class MultipleTerminalTests(unittest.TestCase):
    def setUp(self):
        shell.close_all()
        self.exe=patch.object(shell,'executable',return_value='fake')
        self.session=patch.object(shell,'PowerShellSession',FakeSession)
        self.exe.start();self.session.start()
    def tearDown(self):
        shell.close_all();self.session.stop();self.exe.stop()
    def test_three_independent_sessions(self):
        ids=[shell.open_session()['session'] for _ in range(3)]
        self.assertEqual(len(set(ids)),3)
        self.assertEqual(shell.open_session()['error'],'TERMINAL_LIMIT')
        first=shell.get_session(ids[0]);other=shell.get_session(ids[1])
        shell.close_session(ids[0]);self.assertTrue(first.closed);self.assertFalse(other.closed)
        with self.assertRaises(ValueError):shell.get_session(ids[0])
        self.assertTrue(shell.open_session()['ok'])
    def test_close_all(self):
        a=shell.get_session(shell.open_session()['session'])
        b=shell.get_session(shell.open_session()['session'])
        shell.close_all();self.assertTrue(a.closed and b.closed)
        self.assertFalse(shell.SESSIONS)
if __name__=='__main__':unittest.main()
