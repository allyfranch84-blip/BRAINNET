from pathlib import Path
import tempfile
import threading
import unittest

from brain_self.cognitive_file_organizer import CognitiveFileOrganizer


class OrganizerTests(unittest.TestCase):
    def test_inventory_cache_and_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'notes.md').write_text('documento', encoding='utf-8')
            (root / 'module.py').write_text('import os\n', encoding='utf-8')
            (root / 'trace.log').write_text('log', encoding='utf-8')
            organizer = CognitiveFileOrganizer(root)
            first = organizer.inventory()
            self.assertEqual(len(first['files']), 3)
            self.assertEqual(organizer.inventory()['reused'], 3)
            plan = organizer.plan(first)
            self.assertEqual(len(plan['proposals']), 1)
            with self.assertRaises(PermissionError):
                organizer.apply(plan, root / 'journal.json')
            applied = organizer.apply(plan, root / 'journal.json', authorized=True)
            self.assertEqual(applied['events'][0]['state'], 'verified')
            self.assertTrue((root / 'generated' / 'trace.log').exists())
            organizer.rollback(root / 'journal.json')
            self.assertTrue((root / 'trace.log').exists())

    def test_collision_and_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'trace.log').write_text('log', encoding='utf-8')
            organizer = CognitiveFileOrganizer(root)
            plan = organizer.plan(organizer.inventory())
            (root / 'generated').mkdir()
            (root / 'generated' / 'trace.log').write_text('occupied', encoding='utf-8')
            with self.assertRaises(ValueError):
                organizer.apply(plan, root / 'journal.json', authorized=True)
            plan['proposals'][0]['target'] = '../escape.log'
            with self.assertRaises(ValueError):
                organizer.apply(plan, root / 'journal.json', authorized=True)

    def test_persistent_cache_and_cancel(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'module.py').write_text('import os\n', encoding='utf-8')
            cache = root / 'cache.json'
            first = CognitiveFileOrganizer(root, cache_file=cache).inventory()
            self.assertEqual(len(first['files']), 1)
            second = CognitiveFileOrganizer(root, cache_file=cache).inventory()
            self.assertGreaterEqual(second['reused'], 1)
            stopped = threading.Event()
            stopped.set()
            self.assertTrue(CognitiveFileOrganizer(root).inventory(cancel=stopped)['interrupted'])


    def test_incomplete_inventory_cannot_propose_or_apply(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'trace.log').write_text('log', encoding='utf-8')
            organizer = CognitiveFileOrganizer(root)
            inventory = organizer.inventory()
            inventory['interrupted'] = True
            plan = organizer.plan(inventory)
            self.assertEqual(plan['status'], 'INCOMPLETE_INVENTORY')
            self.assertEqual(plan['proposals'], [])
            with self.assertRaises(ValueError):
                organizer.apply(plan, root / 'journal.json', authorized=True)
            self.assertTrue((root / 'trace.log').exists())

    def test_cache_excluded_and_hash_budget_revalidated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'trace.log').write_text('log', encoding='utf-8')
            cache = root / 'cache.json'
            organizer = CognitiveFileOrganizer(root, cache_file=cache)
            self.assertTrue(organizer.inventory()['files'][0]['identity'])
            second = CognitiveFileOrganizer(root, cache_file=cache).inventory(max_hash_bytes=0)
            self.assertEqual(len(second['files']), 1)
            self.assertIsNone(second['files'][0]['identity'])
            cache.write_text('{broken', encoding='utf-8')
            self.assertEqual(len(CognitiveFileOrganizer(root, cache_file=cache).inventory()['files']), 1)


if __name__ == '__main__':
    unittest.main()
