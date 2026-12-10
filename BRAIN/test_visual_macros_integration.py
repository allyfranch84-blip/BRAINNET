"""Run against the actual BRAINNET after reviewing/applying the upgrade."""
import json
import unittest
from visual_scene import parse_generated_visual, visual_output_schema, scene_prompt, VisualDraftError

class VisualMacroIntegrationTest(unittest.TestCase):
    def request(self, shapes):
        return json.dumps({'explanation':'Representação matemática','visual':{'type':'scene','title':'Teste','shapes':shapes}})
    def wave(self):
        return dict(kind='wave',color='blue',x=100,y=350,width=800,amplitude=100,cycles=2,phase=0,segments=40)
    def test_existing_abi(self):
        _, spec=parse_generated_visual(self.request([self.wave()]))
        self.assertEqual(spec['version'],1)
        self.assertEqual(len(spec['shapes']),40)
        self.assertTrue(all(x[0]=='line' for x in spec['shapes']))
    def test_legacy(self):
        _,spec=parse_generated_visual(self.request([dict(kind='circle',x=10,y=10,size=80,color='red')]))
        self.assertEqual(spec['shapes'],[['ellipse',10,10,80,80,'red']])
    def test_budget_expanded(self):
        with self.assertRaises(VisualDraftError) as e: parse_generated_visual(self.request([self.wave(),self.wave()]))
        self.assertEqual(e.exception.code,'SHAPE_COUNT')
    def test_schema_and_prompt(self):
        self.assertIn('wave',json.dumps(visual_output_schema('scene')))
        self.assertIn('MACRO',scene_prompt('onda').upper())
    def test_extra_fields_rejected(self):
        wave=self.wave();wave['code']='bad'
        with self.assertRaises(VisualDraftError) as e:parse_generated_visual(self.request([wave]))
        self.assertEqual(e.exception.code,'INVALID_VISUAL_MACRO')
