import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from ui_knowledge_graph import build_knowledge_graph
from ui_scene_graph import build_scene_graph
from ui_semantic_memory import recall_instance, remember_instance
from ui_site_profile import load_profiles
from ui_interface_learning import learn_from_world
from ui_world_model import interpret_ui_world, load_fixture, observe_explicit_window_world, world_chat_reply
from attention_anchor import AttentionRegistry
from test_v97r22_production import make_bridge

FIXTURES = Path(__file__).resolve().parent / 'knowledge' / 'ui_profiles' / 'fixtures'


def _frame(rect):
    return {'coordinate_space': 'screen_physical', 'window_rect': rect, 'registration_id': 'frame1'}


def _ocr(rows):
    out = []
    for row in rows:
        item = dict(row)
        item.setdefault('registration_id', 'frame1')
        item.setdefault('coordinate_space', 'screen_physical')
        out.append(item)
    return out


def world_from_fixture(name):
    data = load_fixture(FIXTURES / name)
    return interpret_ui_world(
        app={'hwnd': 42, 'pid': 20, 'process_name': data['process_name']},
        frame=_frame(data['window_rect']),
        uia=data['uia'],
        ocr=_ocr(data.get('ocr') or []),
    )


class UIWorldModelTests(unittest.TestCase):
    def test_profiles_load(self):
        ids = {p.id for p in load_profiles()}
        self.assertEqual(ids, {'browser', 'chat_ai', 'explorer', 'ide', 'social', 'streaming'})

    def test_tree_nests_by_containment(self):
        app = {'hwnd': 1, 'pid': 2, 'process_name': 'app.exe'}
        scene = build_scene_graph(
            app=app, frame=_frame((0, 0, 100, 100)),
            uia=[
                {'control_type': 'PaneControl', 'rect': (0, 0, 50, 100), 'is_enabled': True, 'is_offscreen': False},
                {'control_type': 'ButtonControl', 'rect': (10, 10, 40, 40), 'is_enabled': True, 'is_offscreen': False, 'invoke_supported': True},
            ])
        graph = build_knowledge_graph(scene)
        self.assertEqual(graph.root.kind.value, 'Window')
        pane = next(c for c in graph.root.children if c.kind.value == 'Panel')
        self.assertTrue(any(c.kind.value == 'Button' for c in pane.children))
        self.assertFalse(graph.to_dict()['action_authorized'])
        self.assertTrue(any(rel.type == 'contained_in' for rel in graph.relations))

    def test_chatgpt_like_is_chat_ai(self):
        result = world_from_fixture('chat_ai_chatgpt.json')
        self.assertEqual(result['status'], 'OBSERVED')
        self.assertEqual(result['category'], 'Chat IA')
        self.assertEqual(result['instance'], 'ChatGPT')
        self.assertFalse(result['generalized'])
        self.assertIn('TYPE', result['possible_actions'])
        self.assertEqual(result['workflow'][0], 'prompt')
        self.assertFalse(result['action_authorized'])
        self.assertNotIn('ChatGPT', json.dumps(result['graph']))
        box = next(e for e in result['important_elements'] if e['kind'] == 'Textbox')
        self.assertIn('write', box['affordances'])
        self.assertIn('paste', box['affordances'])
        self.assertTrue(box['object_state']['enabled'])
        self.assertTrue(any(rel['type'] == 'connected_to' for rel in result['relations']))
        self.assertGreaterEqual(result['support'], 0.5)

    def test_perplexity_like_generalizes_to_chat_ai(self):
        result = world_from_fixture('chat_ai_unknown.json')
        self.assertEqual(result['status'], 'OBSERVED')
        self.assertEqual(result['category'], 'Chat IA')
        self.assertEqual(result['instance'], 'UNKNOWN')
        self.assertTrue(result['generalized'])

    def test_youtube_like_is_streaming(self):
        result = world_from_fixture('streaming_youtube.json')
        self.assertEqual(result['category'], 'Streaming')
        self.assertEqual(result['instance'], 'YouTube')
        self.assertEqual(result['workflow'][0], 'search')
        self.assertIn('VideoPlayer', result['kinds'])
        self.assertTrue(any(rel['type'] == 'has' for rel in result['relations']))

    def test_cursor_like_is_ide(self):
        result = world_from_fixture('ide_cursor.json')
        self.assertEqual(result['category'], 'IDE')
        self.assertEqual(result['instance'], 'Cursor')
        self.assertIn('explorer', result['workflow'])

    def test_feed_like_is_social(self):
        result = world_from_fixture('social_feed.json')
        self.assertEqual(result['category'], 'Rede social')

    def test_empty_is_inconclusive(self):
        result = interpret_ui_world(
            app={'hwnd': 1, 'pid': 2, 'process_name': 'unknown.exe'},
            frame=_frame((0, 0, 10, 10)), uia=[])
        self.assertEqual(result['status'], 'INCONCLUSIVE')
        self.assertIsNone(result['category'])

    def test_browser_and_explorer_categories(self):
        browser = world_from_fixture('browser_tabs.json')
        self.assertEqual(browser['category'], 'Navegador')
        explorer = world_from_fixture('explorer_files.json')
        self.assertEqual(explorer['category'], 'Explorador de arquivos')

    def test_attention_anchor_does_not_move(self):
        registry = AttentionRegistry()
        anchor = registry.attach(hwnd=5, pid=6, element_id='e1', tracked_object='Button', bbox=(1, 2, 3, 4),
                                 observation_id='obs')
        resolved = registry.resolve_physical_target(anchor.anchor_id)
        self.assertEqual(resolved['status'], 'RESOLVED')
        self.assertFalse(resolved['physical_moved'])
        self.assertFalse(resolved['action_authorized'])
        self.assertEqual(registry.physical.cursor_id, '0')
        self.assertFalse(registry.physical.moved)
        self.assertIn('attention_anchor', resolved)

    def test_semantic_memory_roundtrip_temp(self):
        with tempfile.TemporaryDirectory() as folder:
            path = remember_instance(folder, instance='ChatGPT', category='Chat IA',
                                     elements=['textbox', 'send_button'], workflow=['prompt'])
            self.assertTrue(path.is_file())
            recalled = recall_instance(folder, 'ChatGPT')
            self.assertEqual(recalled['category'], 'Chat IA')
            self.assertFalse(recalled['action_authorized'])

    def test_synthetic_screenshot_ocr_tokens(self):
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest('PIL unavailable')
        image = Image.new('RGB', (200, 80), 'white')
        ImageDraw.Draw(image).text((10, 30), 'Send', fill='black')
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as handle:
            image.save(handle.name)
            screenshot = handle.name
        self.assertGreater(Path(screenshot).stat().st_size, 0)
        result = interpret_ui_world(
            app={'hwnd': 8, 'pid': 9, 'process_name': 'chrome.exe'},
            frame=_frame((0, 0, 200, 80)),
            uia=[
                {'control_type': 'EditControl', 'rect': (0, 40, 140, 80), 'is_enabled': True, 'is_offscreen': False},
                {'control_type': 'ButtonControl', 'rect': (150, 40, 200, 80), 'is_enabled': True, 'is_offscreen': False, 'invoke_supported': True},
            ],
            ocr=_ocr([{'role': 'text', 'name': 'Send', 'bbox': (150, 40, 190, 70), 'confidence': 0.9, 'interactions': []}]),
        )
        self.assertEqual(result['category'], 'Chat IA')

    def test_observe_keeps_names_out_of_chat(self):
        window = {'hwnd': 42, 'pid': 20, 'started': 123.0, 'rect': (0, 0, 100, 100)}
        rows = [
            {'name': 'SEGREDO', 'control_type': 'EditControl', 'rect': (0, 80, 80, 99), 'is_enabled': True, 'is_offscreen': False},
            {'name': 'ENVIAR', 'control_type': 'ButtonControl', 'rect': (81, 80, 99, 99), 'is_enabled': True, 'is_offscreen': False, 'invoke_supported': True},
        ]
        result = observe_explicit_window_world(
            42, 20, scanner=lambda *a, **k: rows, provider_available=True,
            inspector=lambda hwnd: window, process_name='chrome.exe')
        self.assertNotIn('SEGREDO', result['reply'])
        self.assertNotIn('ENVIAR', result['reply'])
        self.assertNotIn('rows', result)
        self.assertFalse(result['execution_authorized'])
        self.assertIn('âncoras de atenção', result['reply'])

    def test_command_requires_explicit_window(self):
        foreground = Mock(return_value={'hwnd': 999, 'pid': 99})
        scan = Mock()
        bridge = make_bridge()
        bridge._kernel.context_engine = SimpleNamespace(capture_foreground_context=foreground)
        bridge._kernel.eye = SimpleNamespace(scan_uia_properties=scan)
        result = bridge.send_command('/uia world')
        self.assertEqual(result['status'], 'TARGET_REQUIRED')
        foreground.assert_not_called()
        scan.assert_not_called()

    def test_command_classifies_without_foreground(self):
        window = {'hwnd': 42, 'pid': 20, 'started': 123.0, 'rect': (0, 0, 100, 100)}
        foreground = Mock(return_value={'hwnd': 999, 'pid': 99})
        rows = [
            {'name': 'CONFIDENCIAL', 'control_type': 'EditControl', 'rect': (0, 80, 80, 99)},
            {'name': 'CONFIDENCIAL2', 'control_type': 'ButtonControl', 'rect': (81, 80, 99, 99), 'invoke_supported': True},
            {'name': 'DOC', 'control_type': 'DocumentControl', 'rect': (0, 0, 99, 79)},
        ]
        scan = Mock(return_value=rows)
        bridge = make_bridge()
        bridge._kernel.context_engine = SimpleNamespace(capture_foreground_context=foreground)
        bridge._kernel.eye = SimpleNamespace(scan_uia_properties=scan)
        proc = SimpleNamespace(name=lambda: 'chrome.exe')
        with patch('uia_chat_readonly.inspect_window', return_value=window), \
             patch('perception_eye.HAS_UIA_NATIVE', True), \
             patch('psutil.Process', return_value=proc):
            result = bridge.send_command('/uia world 42 20')
        self.assertEqual(foreground.call_count, 0)
        scan.assert_called_once_with(42, max_controls=100, include_sensitive=False)
        self.assertEqual(result['category'], 'Chat IA')
        self.assertNotIn('CONFIDENCIAL', str(result.get('reply')))
        self.assertFalse(result['action_authorized'])

    def test_incremental_learning_creates_and_refines(self):
        unknown = world_from_fixture('chat_ai_unknown.json')
        known = world_from_fixture('chat_ai_chatgpt.json')
        with tempfile.TemporaryDirectory() as folder:
            created = learn_from_world(unknown, folder)
            self.assertEqual(created['status'], 'CREATED')
            refined = learn_from_world(unknown, folder)
            self.assertEqual(refined['status'], 'REFINED')
            self.assertEqual(refined['observations'], 2)
            skipped = learn_from_world(known, folder)
            self.assertEqual(skipped['status'], 'KNOWN')

    def test_disabled_button_keeps_catalog_but_marks_state(self):
        result = interpret_ui_world(
            app={'hwnd': 1, 'pid': 2, 'process_name': 'app.exe'},
            frame=_frame((0, 0, 100, 100)),
            uia=[{'control_type': 'ButtonControl', 'rect': (10, 10, 40, 40),
                  'is_enabled': False, 'is_offscreen': False, 'invoke_supported': True}])
        button = next(e for e in result['important_elements'] if e['kind'] == 'Button')
        self.assertIn('click', button['affordances'])
        self.assertTrue(button['object_state']['disabled'])
        self.assertFalse(button['action_authorized'])

    def test_reply_inconclusive_status(self):
        text = world_chat_reply({'status': 'INCONCLUSIVE', 'hwnd': 1, 'pid': 2, 'reason': 'x'})
        self.assertIn('INCONCLUSIVE', text)
        self.assertIn('Nenhuma ação autorizada', text)


if __name__ == '__main__':
    unittest.main()
