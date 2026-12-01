from ui_scene_graph import build_scene_graph
from ui_semantic_memory import SpatialConceptMemory


APP = {'hwnd': 1, 'pid': 2, 'process_started': 100.0}
FRAME = {'coordinate_space': 'screen_physical',
         'window_rect': (0, 0, 200, 100), 'registration_id': 'f1'}


def scene(now, *, app=APP, frame=FRAME, registration='f1', role='textbox',
          bbox=(20, 60, 180, 90), source='visual'):
    row = {'role': role, 'name': 'PRIVATE_LABEL', 'bbox': bbox,
           'registration_id': registration, 'coordinate_space': 'screen_physical',
           'confidence': 0.8, 'interactions': []}
    return build_scene_graph(app=app, frame=frame, observed_at=now, **{source: [row]})


def test_concept_recalled_after_shift_and_resize_without_native_sources():
    now = [10.0]
    memory = SpatialConceptMemory(clock=lambda: now[0])
    assert memory.remember_scene(scene(10.0)) == 1
    now[0] += 1
    assert memory.remember_scene(scene(11.0, role='button', bbox=(180, 60, 200, 90))) == 1
    hints = memory.recall(app=APP, kind='Textbox', window_rect=(100, 100, 500, 300))
    assert len(hints) == 1
    assert hints[0]['search_roi'] == (140, 220, 460, 280)
    assert hints[0]['status'] == 'REMEMBERED'
    assert hints[0]['requires_revalidation'] and not hints[0]['action_authorized']
    assert 'write' in hints[0]['catalog_affordances']
    assert 'PRIVATE_LABEL' not in str(hints)
    assert hints[0]['sources'] == ('VISION',)


def test_unregistered_or_out_of_window_evidence_is_not_remembered():
    memory = SpatialConceptMemory(clock=lambda: 10.0)
    assert memory.remember_scene(scene(10.0, registration='wrong')) == 0
    assert memory.remember_scene(scene(10.0, bbox=(0, 0, 201, 80))) == 0
    assert memory.remember_scene(scene(10.0, app={'hwnd': 1, 'pid': 2})) == 0
    assert memory.recall(app=APP, kind='Textbox', window_rect=FRAME['window_rect']) == []


def test_identity_reuse_expiry_and_capacity():
    now = [10.0]
    memory = SpatialConceptMemory(capacity=1, ttl=5, clock=lambda: now[0])
    memory.remember_scene(scene(10.0))
    assert memory.recall(app={**APP, 'process_started': 101.0}, kind='Textbox',
                         window_rect=FRAME['window_rect']) == []
    now[0] = 11.0
    memory.remember_scene(scene(11.0, role='button'))
    assert memory.recall(app=APP, kind='Textbox', window_rect=FRAME['window_rect']) == []
    assert len(memory.recall(app=APP, kind='Button', window_rect=FRAME['window_rect'])) == 1
    now[0] = 16.0
    assert memory.recall(app=APP, kind='Button', window_rect=FRAME['window_rect']) == []


def test_repeated_scene_is_not_counted_as_new_evidence():
    now = [10.0]
    memory = SpatialConceptMemory(clock=lambda: now[0])
    first = scene(10.0, source='ocr')
    assert memory.remember_scene(first) == 1
    now[0] = 11.0
    assert memory.remember_scene(first) == 0
    assert memory.remember_scene(scene(11.0, source='ocr')) == 1
    hints = memory.recall(app=APP, kind='Textbox', window_rect=FRAME['window_rect'])
    assert hints[0]['observations'] == 2 and hints[0]['sources'] == ('OCR',)
