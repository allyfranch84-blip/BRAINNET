"""General interface lesson and transfer test, isolated H-MEM only."""
import tempfile
import unittest
from pathlib import Path

from moac_taught_relations import (GENERAL_LESSON, INTERFACE_LESSON, chat_explanation,
                                   lab_index, teach_general_interface)


class InterfaceLessonTests(unittest.TestCase):
    def test_general_lesson_reuses_realizer_and_abstains_from_execution(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "teacher-writing" / "hmem_test.db"
            index = lab_index(path, create=True)
            taught = teach_general_interface(index)
            self.assertEqual(taught["added"], len(INTERFACE_LESSON + GENERAL_LESSON))
            self.assertEqual(teach_general_interface(index)["added"], 0)
            topics = {subject for subject, *_ in INTERFACE_LESSON + GENERAL_LESSON}
            queries = [f"O que é {topic}?" for topic in sorted(topics)]
            results = [chat_explanation(path, q) for q in queries]
            self.assertTrue(all(r and r["chat_vehicle"]["path"] == "VEHICLE_TAUGHT_RELATIONS"
                                for r in results))
            self.assertTrue(all(not r["dispatched"] and not r["goal_verified"] for r in results))
            self.assertTrue(all(not r["chat_vehicle"]["facts_verified"] for r in results))
            self.assertTrue(all("sem validação factual independente" in r["reply"] for r in results))
            interface = chat_explanation(path, "O que é interface gráfica?")
            self.assertEqual(interface["chat_vehicle"]["concepts"], 2)
            self.assertIn("receber uma ação", interface["reply"])

    def test_lesson_marks_actions_as_descriptions_and_not_authorization(self):
        relations = {(s, p, o) for s, p, o, _ in INTERFACE_LESSON}
        self.assertIn(("ver", "has_function", "observar o estado visível"), relations)
        self.assertIn(("ação", "depends_on", "permissão compatível"), relations)
        self.assertIn(("ação", "depends_on", "verificação posterior"), relations)


if __name__ == "__main__":
    unittest.main()
