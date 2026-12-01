from collections import deque
from PIL import Image, ImageDraw, ImageEnhance
import numpy as np

from concept_cortex import ConceptCortex
from hyperdimensional import FHRRHyperdimensionalEngine


def setup():
    cortex = ConceptCortex.__new__(ConceptCortex)
    cortex.hdc = FHRRHyperdimensionalEngine(dim=1024)
    image = Image.new('RGB', (40, 40), 'white')
    ImageDraw.Draw(image).polygon([(4, 4), (35, 20), (4, 35), (12, 20)], fill='black')
    return cortex, image


def region(image, x=0, y=0):
    return {'crop': image, 'x': x, 'y': y, 'w': image.width, 'h': image.height}


def test_known_symbol_reuses_existing_shape_across_positions_and_brightness():
    cortex, image = setup()
    cortex.hdc.register_cleanup('FORMA_enviar_abcdef12', cortex.hash_visual_para_fhrr(image))
    dim = ImageEnhance.Brightness(image).enhance(0.75)
    result = cortex.rank_symbol_regions([region(dim, 120, 30)], target='Enviar')
    assert result['status'] == 'SHAPE_CANDIDATE'
    assert result['bbox'] == (120, 30, 160, 70)
    assert result['similarity'] >= 0.875
    assert not result['concept_verified'] and not result['action_authorized']
    assert result['ocr_calls'] == result['llm_calls'] == result['vlm_calls'] == 0


def test_same_shape_different_function_is_ambiguous():
    cortex, image = setup()
    vector = cortex.hash_visual_para_fhrr(image)
    cortex.hdc.register_cleanup('FORMA_enviar_abcdef12', vector)
    cortex.hdc.register_cleanup('FORMA_avancar_12345678', vector)
    result = cortex.rank_symbol_regions([region(image)], target='enviar')
    assert result['status'] == 'AMBIGUOUS' and 'bbox' not in result


def test_duplicate_targets_are_ambiguous_even_with_same_label():
    cortex, image = setup()
    cortex.hdc.register_cleanup('FORMA_enviar_abcdef12', cortex.hash_visual_para_fhrr(image))
    result = cortex.rank_symbol_regions([region(image), region(image, 50)], target='enviar')
    assert result['status'] == 'AMBIGUOUS'


def test_blank_and_other_namespace_cannot_prove_shape():
    cortex, image = setup()
    vector = cortex.hash_visual_para_fhrr(image)
    cortex.hdc.register_cleanup('SPATIAL_enviar_abcdef12', vector)
    assert cortex.rank_symbol_regions([region(image)], target='enviar')['status'] == 'NO_KNOWN_SHAPE'
    blank = Image.new('RGB', (40, 40), 'white')
    cortex.hdc.register_cleanup('FORMA_enviar_abcdef12', cortex.hash_visual_para_fhrr(blank))
    assert cortex.rank_symbol_regions([region(blank)], target='enviar')['status'] == 'NO_KNOWN_SHAPE'


def test_budget_and_exact_function_names():
    cortex, image = setup()
    cortex.hdc.register_cleanup('FORMA_reenviar_abcdef12', cortex.hash_visual_para_fhrr(image))
    result = cortex.rank_symbol_regions([region(image)] * 8, target='enviar', max_regions=2)
    assert result['regions_examined'] == 2 and result['status'] == 'NO_KNOWN_SHAPE'


def test_namespace_ranking_preserves_ring_alignment():
    hdc = FHRRHyperdimensionalEngine(dim=128)
    hdc.cleanup_keys = deque(maxlen=3)
    vectors = [hdc.generate_vector(str(i)) for i in range(4)]
    for i, vector in enumerate(vectors):
        hdc.register_cleanup(f'FORMA_{i}_abcdef12', vector)
    result = hdc.rank_cleanup_prefix(vectors[3], prefix='FORMA_', limit=3)
    assert result[0][0] == 'FORMA_3_abcdef12'
    assert np.isclose(result[0][1], 1.0, atol=1e-5)
    assert all(key != 'FORMA_0_abcdef12' for key, _ in result)
