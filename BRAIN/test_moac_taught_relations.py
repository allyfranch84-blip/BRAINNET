"""Actual H-MEM and realizer regression; no network or GUI."""
import tempfile
import unittest
from pathlib import Path
from moac_taught_relations import lab_index, teach, compose, chat_explanation
from moac_writing_transfer_probe import lesson


class TeacherWritingTests(unittest.TestCase):
    def test_persistent_relations_and_unseen_question(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "teacher-writing" / "hmem_test.db"
            index = lab_index(db, create=True)
            self.assertIsNone(compose(index, "neurônio"))
            count = teach(index, "lesson", lesson())["added"]
            self.assertEqual(count, len(lesson()))
            self.assertEqual(teach(index, "lesson", lesson())["added"], 0)
            fresh = lab_index(db)
            result = compose(fresh, "neurônio")
            self.assertTrue(result["surface_verified"])
            self.assertFalse(result["facts_verified"])
            self.assertEqual(result["claims"], len(lesson()))
            self.assertIn("potenciais de ação", result["body"])
            self.assertIn("gradientes iônicos", result["body"])
            self.assertIn("## Conceito axônio", result["body"])
            self.assertNotIn("## Conceito:", result["body"])
            self.assertTrue(all(r["evidence"] for r in result["references"]))
            reply = chat_explanation(db, "O que é axônio?")
            self.assertEqual(reply["chat_vehicle"]["path"], "VEHICLE_TAUGHT_RELATIONS")
            self.assertTrue(reply["semantic_learning_blocked"])
            deep = chat_explanation(db, "Explique detalhadamente como funciona um neurônio.")
            self.assertEqual(deep["status"], "INCOMPLETE")
            self.assertIsNone(chat_explanation(db, "O que é mitocôndria?"))

    def test_invalid_lesson_not_partially_stored(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "teacher-writing" / "hmem_test.db"
            index = lab_index(db, create=True)
            data = lesson()
            data[-1]["link"] = "mitocôndria"
            with self.assertRaises(ValueError):
                teach(index, "invalid", data)
            self.assertIsNone(compose(index, "neurônio"))

    def test_reject_operational_path(self):
        with self.assertRaises(ValueError):
            lab_index("hmem_memory.db", create=True)


if __name__ == "__main__":
    unittest.main()
