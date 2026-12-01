from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image

from visual_attention import VisualAttentionManager


def test_direct_roi_avoids_full_capture_and_reports_pixels():
    vision = Mock()
    vision.capture_screen_region.return_value = Image.new('RGB', (160, 80), 'white')
    context = Mock()
    context.capture_foreground_context.return_value = {'hwnd': 10, 'pid': 20}
    kernel = SimpleNamespace(context_engine=context, eye=None, vision=vision)
    attention = VisualAttentionManager(kernel, min_capture_interval=1)
    result = attention.observe(roi=(20, 30, 180, 110))
    assert result['capture_mode'] == 'direct_roi'
    assert result['capture_pixels'] == 12800
    vision.capture_screen_region.assert_called_once_with((20, 30, 180, 110))
    vision.capture_ui_observation.assert_not_called()
    vision.extrair_texto_e_coordenadas.assert_not_called()


def test_distinct_regions_never_count_as_same_object():
    now = [0.0]
    vision = Mock()
    vision.capture_screen_region.return_value = Image.new('RGB', (160, 80), 'white')
    context = Mock()
    context.capture_foreground_context.return_value = {'hwnd': 10, 'pid': 20}
    attention = VisualAttentionManager(SimpleNamespace(context_engine=context, eye=None, vision=vision),
                                       min_capture_interval=1, clock=lambda: now[0])
    a, b = (0, 0, 160, 80), (160, 0, 320, 80)
    assert not attention.observe(roi=a)['region_persistent']
    now[0] += 2
    second = attention.observe(roi=b)
    assert not second['region_persistent'] and not second['visual_changed']
    now[0] += 2
    assert attention.observe(roi=b)['region_persistent']
    now[0] += 2
    vision.capture_screen_region.return_value = Image.new('RGB', (160, 80), 'black')
    assert attention.observe(roi=b)['visual_changed']


def test_rate_limited_read_does_not_report_stale_capture():
    vision = Mock()
    vision.capture_screen_region.return_value = Image.new('RGB', (160, 80), 'white')
    context = Mock()
    context.capture_foreground_context.return_value = {'hwnd': 10, 'pid': 20}
    attention = VisualAttentionManager(SimpleNamespace(context_engine=context, eye=None, vision=vision),
                                       clock=lambda: 0.0)
    attention.observe(roi=(0, 0, 160, 80))
    result = attention.observe(roi=(160, 0, 320, 80))
    assert result['rate_limited'] and not result['observation_fresh']
    assert not result['capture_performed'] and result['capture_pixels'] == 0
    assert result['observed_roi'] is None and not result['region_persistent']
    vision.capture_screen_region.assert_called_once()


def test_window_capture_fallback_translates_physical_roi():
    vision = SimpleNamespace(capture_ui_observation=Mock(return_value=(
        Image.new('RGB', (400, 200)), (-200, 100, 200, 300), {})),
        extrair_texto_e_coordenadas=Mock(return_value=[]))
    context = Mock()
    context.capture_foreground_context.return_value = {'hwnd': 10, 'pid': 20}
    attention = VisualAttentionManager(SimpleNamespace(context_engine=context, eye=None, vision=vision),
                                       enable_ocr=True)
    roi = (-180, 120, -20, 200)
    result = attention.observe(roi=roi)
    assert result['observed_roi'] == roi and result['capture_pixels'] == 80000
    assert vision.extrair_texto_e_coordenadas.call_args.args[0].size == (160, 80)
