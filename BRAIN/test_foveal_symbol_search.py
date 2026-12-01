from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image, ImageDraw
import pytest

from concept_cortex import ConceptCortex
from hyperdimensional import FHRRHyperdimensionalEngine
from visual_attention import VisualAttentionManager

APP = {'hwnd': 1, 'pid': 2, 'process_started': 100.0}
RECT = (-200, 0, 440, 240)


def fixture():
    ctx = {**APP, 'window_rect': RECT}
    symbol = Image.new('RGB', (40, 40), 'white')
    ImageDraw.Draw(symbol).polygon([(4, 4), (35, 20), (4, 35), (12, 20)], fill='black')
    cortex = ConceptCortex.__new__(ConceptCortex)
    cortex.hdc = FHRRHyperdimensionalEngine(dim=1024)
    cortex.hdc.register_cleanup('FORMA_enviar_abcdef12', cortex.hash_visual_para_fhrr(symbol))
    vision = Mock()
    def capture(roi):
        image = Image.new('RGB', (roi[2]-roi[0], roi[3]-roi[1]), 'white')
        image.paste(symbol, (10, 15))
        return image
    vision.capture_screen_region.side_effect = capture
    vision.encontrar_regioes_de_interesse.return_value = [{'x':10,'y':15,'w':40,'h':40}]
    eye = Mock()
    attention = VisualAttentionManager(SimpleNamespace(
        vision=vision, eye=eye, concept_cortex=cortex,
        context_engine=SimpleNamespace(capture_foreground_context=lambda: dict(ctx))))
    return attention, vision, eye, ctx, cortex, symbol


def search(attention, **kwargs):
    return attention.search_symbol_foveal(app=APP, kind='Button', target='Enviar',
        authorized=True, process_started=lambda pid: 100.0, **kwargs)


def test_memory_first_shape_with_real_fhrr_and_physical_coordinates():
    attention, vision, eye, ctx, cortex, symbol = fixture()
    memory = Mock()
    memory.recall.return_value = [{'search_roi': (300, 160, 340, 200)}]
    result = search(attention, spatial_memory=memory)
    assert result['status'] == 'SHAPE_CANDIDATE'
    assert result['bbox'] == (130, 135, 170, 175)
    assert result['origin'] == 'memory' and result['capture_pixels'] == 38400
    assert result['shape_regions_examined'] == result['shape_calls'] == 1
    assert result['ocr_calls'] == result['vlm_calls'] == result['llm_calls'] == 0
    assert not result['concept_verified'] and not result['action_authorized']
    vision.extrair_texto_e_coordenadas.assert_not_called()
    vision.capture_ui_observation.assert_not_called()
    eye.scan_window_controls.assert_not_called()


def test_shape_collision_remains_ambiguous():
    attention, vision, eye, ctx, cortex, symbol = fixture()
    cortex.hdc.register_cleanup('FORMA_avancar_12345678', cortex.hash_visual_para_fhrr(symbol))
    result = search(attention)
    assert result['status'] == 'AMBIGUOUS' and 'bbox' not in result


def test_global_shape_budget_applies_across_tiles():
    attention, vision, eye, ctx, cortex, symbol = fixture()
    vision.encontrar_regioes_de_interesse.return_value = [{'x':60,'y':15,'w':40,'h':40}]
    result = search(attention, max_symbol_candidates=2)
    assert result['status'] == 'BUDGET_EXHAUSTED'
    assert result['shape_regions_examined'] == 2 and result['regions_examined'] == 2
    assert result['ocr_calls'] == 0


def test_context_change_during_region_extraction_discards_candidate():
    attention, vision, eye, ctx, cortex, symbol = fixture()
    def detect(image):
        ctx['hwnd'] = 5
        return [{'x':10,'y':15,'w':40,'h':40}]
    vision.encontrar_regioes_de_interesse.side_effect = detect
    result = search(attention)
    assert result['status'] == 'TARGET_CHANGED' and 'bbox' not in result


def test_missing_cortex_or_authorization_never_captures():
    attention, vision, eye, ctx, cortex, symbol = fixture()
    with pytest.raises(PermissionError):
        attention.search_symbol_foveal(app=APP, kind='Button', target='Enviar')
    attention.kernel.concept_cortex = None
    assert search(attention)['status'] == 'UNAVAILABLE'
    vision.capture_screen_region.assert_not_called()
