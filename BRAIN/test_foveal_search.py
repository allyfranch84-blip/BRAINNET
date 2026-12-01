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
