import unittest
from cognitive_activity_receipts import publish

class CognitiveReceiptsTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.push = lambda name, data: self.events.append((name, data))

    def test_boundaries(self):
        for kind in ("expression_plan_started", "expression_plan_built", "expression_plan_failed", "source_study_started"):
            self.assertTrue(publish(self.push, "task", kind))
        self.assertEqual(len(self.events), 4)
        self.assertTrue(all(name == "aios:reasoning" and event["task_id"] == "task" for name, event in self.events))

    def test_storage_receipt(self):
        self.assertTrue(publish(self.push, "task", "study_proposals_stored",
            {"status": "PROPOSED", "facts_verified": False, "added": 3, "private": "not copied"}))
        event = self.events[0][1]
        self.assertEqual(event["units_added"], 3)
        self.assertIs(event["facts_verified"], False)
        self.assertNotIn("private", event)

    def test_rejected_receipts(self):
        for added in (0, -1, True, 1.5, "2", 1000001):
            self.assertFalse(publish(self.push, "task", "study_proposals_stored",
                {"status": "PROPOSED", "facts_verified": False, "added": added}))
        self.assertFalse(publish(self.push, "task", "study_proposals_stored", {"status": "PROPOSED", "facts_verified": True, "added": 1}))
        self.assertFalse(publish(self.push, "task", "unknown"))
        self.assertEqual(self.events, [])

    def test_transport_failure(self):
        def broken(*args):
            raise RuntimeError("transport")
        self.assertFalse(publish(broken, "task", "expression_plan_started"))

if __name__ == "__main__":
    unittest.main()
