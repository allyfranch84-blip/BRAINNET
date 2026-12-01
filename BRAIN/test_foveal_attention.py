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


def _memory_fixture(**options):
    now = [0.0]
    ctx = {'hwnd': 10, 'pid': 20, 'window_rect': (0, 0, 800, 600)}
    vision = Mock()
    vision.capture_screen_region.side_effect = lambda roi: Image.new(
        'RGB', (roi[2]-roi[0], roi[3]-roi[1]), 'white')
    context = SimpleNamespace(capture_foreground_context=lambda: dict(ctx))
    attention = VisualAttentionManager(
        SimpleNamespace(context_engine=context, eye=None, vision=vision),
        min_capture_interval=1, clock=lambda: now[0], **options)
    return attention, vision, now, ctx


def test_memory_survives_shift_without_claiming_continuous_observation():
    attention, vision, now, ctx = _memory_fixture()
    a, b = (0, 0, 160, 80), (160, 0, 320, 80)
    assert attention.observe(roi=a)['region_memory_status'] == 'OBSERVED'
    now[0] += 2
    attention.observe(roi=b)
    remembered = attention.remembered_regions(hwnd=10, pid=20)
    assert {row['roi'] for row in remembered} == {a, b}
    assert all(row['status'] == 'REMEMBERED' and row['requires_revalidation']
               and not row['action_authorized'] for row in remembered)
    assert vision.capture_screen_region.call_count == 2
    now[0] += 2
    vision.capture_screen_region.side_effect = None
    vision.capture_screen_region.return_value = Image.new('RGB', (160, 80), 'black')
    result = attention.observe(roi=a)
    assert result['region_memory_status'] == 'REOBSERVED'
    assert result['region_revisited'] and result['region_changed_since_seen']
    assert result['region_previous_age_seconds'] == 4
    assert not result['region_persistent']
    vision.capture_ui_observation.assert_not_called()


def test_memory_is_bounded_and_expires():
    attention, vision, now, ctx = _memory_fixture(max_remembered_regions=2, region_memory_ttl=5)
    a, b, c = (0, 0, 160, 80), (160, 0, 320, 80), (320, 0, 480, 80)
    for roi in (a, b, c):
        attention.observe(roi=roi)
        now[0] += 2
    assert {row['roi'] for row in attention.remembered_regions(hwnd=10, pid=20)} == {b, c}
    now[0] = 10
    assert attention.remembered_regions(hwnd=10, pid=20) == []
    assert attention.observe(roi=c)['region_memory_status'] == 'OBSERVED'


def test_memory_is_scoped_to_window_and_geometry():
    attention, vision, now, ctx = _memory_fixture()
    roi = (0, 0, 160, 80)
    attention.observe(roi=roi)
    assert attention.remembered_regions(hwnd=10, pid=21) == []
    assert attention.remembered_regions(hwnd=10, pid=20, window_rect=(0, 0, 400, 300)) == []
    now[0] += 2
    ctx['window_rect'] = (0, 0, 400, 300)
    assert attention.observe(roi=roi)['region_memory_status'] == 'OBSERVED'
    now[0] += 2
    ctx['pid'] = 21
    assert attention.observe(roi=roi)['region_memory_status'] == 'OBSERVED'


def test_limited_observation_does_not_claim_memory_revalidation():
    attention, vision, now, ctx = _memory_fixture()
    roi = (0, 0, 160, 80)
    attention.observe(roi=roi)
    now[0] += 2
    assert attention.observe(roi=roi)['region_revisited']
    result = attention.observe(roi=roi)
    assert result['region_memory_status'] == 'UNKNOWN'
    assert not result['region_revisited'] and result['region_changed_since_seen'] is None
    assert vision.capture_screen_region.call_count == 2
