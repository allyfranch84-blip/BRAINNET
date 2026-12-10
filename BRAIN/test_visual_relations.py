import copy
import unittest
from visual_relations import compile_relation_map, relation_schema, relation_text


def draft():
    return {'type': 'relation_map', 'title': 'Aprendizagem',
            'nodes': [{'id': 'a', 'label': 'Memória'}, {'id': 'b', 'label': 'Procedimento'},
                      {'id': 'c', 'label': 'Verificação'}],
            'relations': [{'subject': 'a', 'predicate': 'recupera', 'object': 'b'},
                          {'subject': 'c', 'predicate': 'avalia', 'object': 'b'}]}


class RelationMapTest(unittest.TestCase):
    def test_direction_and_incidence(self):
        scene, graph = compile_relation_map(draft())
        self.assertEqual([(e['subject'], e['predicate'], e['object']) for e in graph['edges']],
                         [('a', 'recupera', 'b'), ('c', 'avalia', 'b')])
        self.assertEqual(len(scene['shapes']), 12)
        self.assertEqual(scene['type'], 'scene')
        self.assertIn('Memória — recupera → Procedimento', relation_text(graph))
        self.assertFalse(graph['facts_verified'])
        self.assertTrue(all(e['status'] == 'UNVERIFIED' for e in graph['edges']))

    def test_deterministic_no_mutation(self):
        d = draft()
        saved = copy.deepcopy(d)
        self.assertEqual(compile_relation_map(d), compile_relation_map(d))
        self.assertEqual(d, saved)

    def test_max_rows_in_bounds(self):
        d = draft()
        d['relations'] = [{'subject': 'a', 'predicate': 'rel'+str(i), 'object': 'b' if i < 7 else 'c'} for i in range(8)]
        scene, graph = compile_relation_map(d)
        self.assertEqual(len(scene['shapes']), 48)
        for row in scene['shapes']:
            self.assertTrue(0 <= row[1] <= 1000 and 0 <= row[2] <= 700)
            if row[0] == 'rect':
                self.assertLessEqual(row[1]+row[3], 1000)
                self.assertLessEqual(row[2]+row[4], 700)
            if row[0] == 'arrow':
                self.assertTrue(0 <= row[3] <= 1000 and 0 <= row[4] <= 700)
        self.assertEqual(len(graph['edges']), 8)

    def test_reversed_edges_remain_distinct(self):
        d = draft()
        d['relations'].append({'subject': 'b', 'predicate': 'recupera', 'object': 'a'})
        _, graph = compile_relation_map(d)
        self.assertEqual(len(graph['edges']), 3)
        self.assertIn('Procedimento — recupera → Memória', relation_text(graph))

    def test_invalid_edges(self):
        for change in ({'subject': 'missing'}, {'object': 'a'}, {'predicate': ''}, {'code': 'x'}):
            d = draft(); d['relations'][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                compile_relation_map(d)

    def test_duplicate_triples(self):
        d = draft(); d['relations'].append(copy.deepcopy(d['relations'][0]))
        with self.assertRaisesRegex(ValueError, 'INVALID_RELATION_EDGE'):
            compile_relation_map(d)

    def test_duplicate_labels_or_ids(self):
        for change in ({'label': 'MEMÓRIA'}, {'id': 'a'}):
            d = draft(); d['nodes'][1].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'DUPLICATE_RELATION_NODE'):
                compile_relation_map(d)

    def test_orphan_node_rejected(self):
        d = draft(); d['nodes'].append({'id': 'd', 'label': 'Órfão'})
        with self.assertRaisesRegex(ValueError, 'UNRENDERED_RELATION_NODE'):
            compile_relation_map(d)

    def test_schema(self):
        s = relation_schema()
        self.assertEqual(s['properties']['type']['enum'], ['relation_map'])
        self.assertFalse(s['additionalProperties'])
        self.assertEqual(s['properties']['relations']['maxItems'], 8)

    def test_reject_excess_and_non_ascii_id(self):
        d = draft(); d['nodes'][0]['id'] = 'á'
        with self.assertRaisesRegex(ValueError, 'INVALID_RELATION_ID'):
            compile_relation_map(d)
        d = draft(); d['relations'] *= 5
        with self.assertRaisesRegex(ValueError, 'INVALID_RELATION_COUNT'):
            compile_relation_map(d)


if __name__ == '__main__': unittest.main()
