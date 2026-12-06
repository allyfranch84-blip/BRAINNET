"""GUI-005: isolated SQLite archive; no real user database."""
import os
import tempfile
import unittest
from unittest.mock import patch
from workspace_chat_archive import save, load, fork
from visual_simulation import simulation_spec

class SimulationArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env=patch.dict(os.environ,{"LOCALAPPDATA":self.temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.visual=simulation_spec("workflow")
        self.state={"version":1,"model":"workflow","params":{"tasks":200,"reuse":60,"tokens":500}}
    def record(self,state):
        return {"id":"one","role":"ai","text":"Original","visual":self.visual,"simulationState":state}
    def test_roundtrip_and_original(self):
        self.assertTrue(save("test",[self.record(self.state)])["ok"])
        row=load("test")[0]
        self.assertEqual(row["visual"],self.visual)
        self.assertEqual(row["simulationState"],self.state)
        self.assertFalse(save("test",[self.record(self.state)])["changed"])
        key=fork("test",0)["id"]
        self.assertEqual(load(key)[0]["simulationState"],self.state)
    def test_reject_invalid_state(self):
        for bad in ({**self.state,"action":"send"},{**self.state,"version":True},{**self.state,"model":"compound"},
                    {**self.state,"params":{"tasks":10}},{**self.state,"params":{**self.state["params"],"tasks":True}},
                    {**self.state,"params":{**self.state["params"],"reuse":101}},
                    {**self.state,"params":{**self.state["params"],"token":"secret"}}):
            with self.subTest(bad=bad):
                save("test",[self.record(bad)])
                row=load("test")[0]
                self.assertNotIn("simulationState",row)
                self.assertEqual(row["visual"],self.visual)
    def test_user_message_does_not_gain_visual_state(self):
        save("test",[{**self.record(self.state),"role":"user"}])
        self.assertNotIn("simulationState",load("test")[0])

if __name__=="__main__":
    unittest.main()
