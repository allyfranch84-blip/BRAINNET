from neural_specialist import coding_hint, resident_inventory, choose_coder


def test_domain_hint():
    assert coding_hint('Implemente uma fila com testes em Python')
    assert coding_hint('Corrija este código')
    assert not coding_hint('Qual a história de Python?')
    assert not coding_hint('Abra a porta')
    assert not coding_hint('/code escreva código Python')


def test_residency_evidence():
    rows = resident_inventory({'models': [
        {'name': 'qwen2.5-coder:3b', 'size': 2200, 'size_vram': 2200, 'context_length': 4096},
        {'name': 'split', 'size': 800, 'size_vram': 300},
        {'name': 'bad', 'size': 10, 'size_vram': 12},
        {'name': 'unknown', 'size': 10},
    ]})
    assert rows['qwen2.5-coder:3b']['placement'] == 'GPU'
    assert rows['split']['placement'] == 'HYBRID'
    assert rows['split']['non_vram_bytes'] == 500
    assert 'bad' not in rows and 'unknown' not in rows
    assert resident_inventory({'models': None}) == {}


def test_selection():
    small, large = 'qwen2.5-coder:3b', 'qwen2.5-coder:7b'
    resident = {large: {'placement': 'GPU', 'context_tokens': 8192}}
    assert choose_coder([small, large], 'FAST', resident, 4096) == small
    assert choose_coder([small, large], 'BALANCED', resident, 4096) == large
    assert choose_coder([small, large], 'BALANCED', resident, 16384) == small
    assert choose_coder([small, large], 'DEEP', {}, 4096) == large
    assert choose_coder([small], 'DEEP', {}, 4096) == small
    assert choose_coder(['qwen2.5:1.5b'], 'FAST', {}, 4096) is None
