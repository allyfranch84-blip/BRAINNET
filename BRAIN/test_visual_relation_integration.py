"""Integration checks for the actual visual vehicle, not Windows rendering."""
import json
import unittest
from visual_scene import parse_generated_visual, visual_output_schema, scene_prompt, VisualDraftError
from visual_representation import visual_text, validate_visual
from test_visual_relations import draft


class RelationIntegrationTest(unittest.TestCase):
    def request(self, visual):
        return json.dumps({'explanation': 'Proposta relacional', 'visual': visual})

    def test_parse_and_scene_abi(self):
        _, scene, graph = parse_generated_visual(self.request(draft()), return_graph=True)
        self.assertEqual(scene, validate_visual(scene))
        self.assertEqual(graph['kind'], 'relation_map')
        self.assertTrue(graph['label_layout_clear'])
        self.assertFalse(graph['conceptual_fidelity_verified'])
        self.assertEqual(len(scene['shapes']), 12)

    def test_same_relations_in_text_and_graph(self):
        _, scene, graph = parse_generated_visual(self.request(draft()), return_graph=True)
        answer = visual_text(scene, graph)
        self.assertIn('Memória — recupera → Procedimento', answer)
        self.assertIn('Verificação — avalia → Procedimento', answer)
        self.assertIn('não verificadas', answer)

    def test_schema_and_prompt(self):
        schema = visual_output_schema('relation_map')
        self.assertEqual(schema['properties']['visual']['properties']['type']['enum'], ['relation_map'])
        self.assertIn('relation_map', scene_prompt('Explique visualmente as relações'))
        self.assertIn('relation_map', json.dumps(visual_output_schema()))

    def test_invalid_reference(self):
        d = draft()
        d['relations'][0]['object'] = 'missing'
        with self.assertRaises(VisualDraftError) as exc:
            parse_generated_visual(self.request(d))
        self.assertEqual(exc.exception.code, 'INVALID_RELATION_MAP')

    def test_legacy_and_required_kind(self):
        old = {'type':'diagram','title':'Fluxo','nodes':[{'id':'a','label':'A'},{'id':'b','label':'B'}],
               'edges':[{'from':'a','to':'b'}]}
        _, spec, graph = parse_generated_visual(self.request(old), return_graph=True)
        self.assertEqual(spec['type'], 'diagram')
        self.assertIsNone(graph)
        with self.assertRaises(VisualDraftError) as exc:
            parse_generated_visual(self.request(draft()), required_kind='assembly')
        self.assertEqual(exc.exception.code, 'REPRESENTATION_MISMATCH')

    def test_no_external_code_or_claims(self):
        d = draft()
        d['facts_verified'] = True
        with self.assertRaises(VisualDraftError):
            parse_generated_visual(self.request(d))
