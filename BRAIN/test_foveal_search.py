from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image
import pytest

from visual_attention import VisualAttentionManager

APP = {'hwnd': 1, 'pid': 2, 'process_started': 100.0}
RECT = (-200, 0, 440, 240)


def fixture():
    ctx = {**APP, 'window_rect': RECT}
    vision = Mock()
    vision.capture_screen_region.side_effect = lambda roi: Image.new(
        'RGB', (roi[2]-roi[0], roi[3]-roi[1]))
    vision.extrair_texto_e_coordenadas.return_value = []
    eye = Mock()
    attention = VisualAttentionManager(SimpleNamespace(
        vision=vision, eye=eye, context_engine=SimpleNamespace(
            capture_foreground_context=lambda: dict(ctx))))
    return attention, vision, eye, ctx


def search(attention, **kwargs):
    return attention.search_text_foveal(app=APP, kind='Button', text='Enviar',
                                        authorized=True, process_started=lambda pid: 100.0, **kwargs)


def row(text='Enviar'):
    return {'texto':text, 'x':5, 'y':10, 'w':30, 'h':12, 'confianca':0.9}


def test_memory_first_and_local_coordinates():
    attention, vision, eye, ctx = fixture()
    memory = Mock()
    memory.recall.return_value = [{'search_roi': (300, 160, 340, 200)}]
    vision.extrair_texto_e_coordenadas.return_value = [row()]
    result = search(attention, spatial_memory=memory)
    assert result['status'] == 'TEXT_CANDIDATE' and result['origin'] == 'memory'
    assert result['capture_pixels'] == 38400 and result['ocr_calls'] == 1
    assert result['bbox'] == (125, 130, 155, 142)
    assert not result['concept_verified'] and not result['action_authorized']
    assert result['uniqueness_scope'] == 'searched_tile_only'
    vision.capture_ui_observation.assert_not_called()
    eye.scan_window_controls.assert_not_called()


def test_budget_stops_search_without_full_capture():
    attention, vision, eye, ctx = fixture()
    result = search(attention, max_regions=2, max_pixels=76800)
    assert result['status'] == 'BUDGET_EXHAUSTED'
    assert result['regions_examined'] == 2 and result['capture_pixels'] == 76800
    assert result['ocr_calls'] == 2 and result['vlm_calls'] == 0
    vision.capture_ui_observation.assert_not_called()


def test_ambiguous_text_never_becomes_action_target():
    attention, vision, eye, ctx = fixture()
    vision.extrair_texto_e_coordenadas.return_value = [row(), {**row(), 'x':50}]
    result = search(attention)
    assert result['status'] == 'AMBIGUOUS' and 'bbox' not in result


def test_context_change_discards_capture():
    attention, vision, eye, ctx = fixture()
    def capture(roi):
        ctx['hwnd'] = 9
        return Image.new('RGB', (320, 120))
    vision.capture_screen_region.side_effect = capture
    assert search(attention)['status'] == 'TARGET_CHANGED'
    vision.extrair_texto_e_coordenadas.assert_not_called()


def test_explicit_authorization_and_identity():
    attention, vision, eye, ctx = fixture()
    with pytest.raises(PermissionError):
        attention.search_text_foveal(app=APP, kind='Button', text='Enviar')
    result = attention.search_text_foveal(app=APP, kind='Button', text='Enviar',
                                          authorized=True, process_started=lambda pid: 101.0)
    assert result['status'] == 'TARGET_CHANGED'
    vision.capture_screen_region.assert_not_called()


def test_identical_region_reuses_ocr_but_recaptures_pixels():
    attention, vision, eye, ctx = fixture()
    vision.extrair_texto_e_coordenadas.return_value = [row()]
    first = search(attention)
    second = search(attention)
    assert first['bbox'] == second['bbox']
    assert first['ocr_pixels'] == 38400
    assert second['ocr_calls'] == second['ocr_pixels'] == 0
    assert second['ocr_cache_hits'] == 1 and second['capture_pixels'] == 38400
    assert vision.capture_screen_region.call_count == 2
    assert vision.extrair_texto_e_coordenadas.call_count == 1
    assert not second['action_authorized']


def test_one_changed_pixel_invalidates_exact_cache():
    attention, vision, eye, ctx = fixture()
    image = Image.new('RGB', (320, 120))
    vision.capture_screen_region.side_effect = None
    vision.capture_screen_region.return_value = image
    vision.extrair_texto_e_coordenadas.return_value = [row()]
    assert search(attention)['ocr_calls'] == 1
    changed = image.copy()
    changed.putpixel((0, 0), (1, 0, 0))
    vision.capture_screen_region.return_value = changed
    result = search(attention)
    assert result['ocr_calls'] == 1 and result['ocr_cache_hits'] == 0


def test_cache_respects_query_threshold_and_explicit_bypass():
    attention, vision, eye, ctx = fixture()
    vision.extrair_texto_e_coordenadas.return_value = [row()]
    search(attention)
    assert search(attention, min_confidence=0.8)['ocr_calls'] == 1
    assert search(attention, reuse_ocr=False)['ocr_calls'] == 1
    other = attention.search_text_foveal(app=APP, kind='Button', text='Outro',
        authorized=True, process_started=lambda pid: 100.0, max_regions=1)
    assert other['ocr_calls'] == 1 and other['ocr_cache_hits'] == 0


def test_cache_expiry_and_clear():
    attention, vision, eye, ctx = fixture()
    now = [0.0]
    attention.clock = lambda: now[0]
    vision.extrair_texto_e_coordenadas.return_value = [row()]
    search(attention)
    now[0] += 31
    assert search(attention)['ocr_calls'] == 1
    attention.clear_ocr_cache()
    assert search(attention)['ocr_calls'] == 1


def test_empty_results_are_scoped_to_each_tile_and_reused():
    attention, vision, eye, ctx = fixture()
    first = search(attention, max_regions=2)
    second = search(attention, max_regions=2)
    assert first['ocr_calls'] == 2 and first['ocr_cache_hits'] == 0
    assert second['ocr_calls'] == 0 and second['ocr_cache_hits'] == 2
    assert second['status'] == 'BUDGET_EXHAUSTED'


def test_invalid_ocr_is_never_cached_as_empty():
    attention, vision, eye, ctx = fixture()
    vision.extrair_texto_e_coordenadas.return_value = None
    assert search(attention)['status'] == 'UNAVAILABLE'
    vision.extrair_texto_e_coordenadas.return_value = [row()]
    result = search(attention)
    assert result['status'] == 'TEXT_CANDIDATE'
    assert result['ocr_calls'] == 1 and result['ocr_cache_hits'] == 0
