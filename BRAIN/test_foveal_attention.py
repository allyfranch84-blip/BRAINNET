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
