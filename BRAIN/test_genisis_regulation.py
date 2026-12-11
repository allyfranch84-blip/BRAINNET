import random
from genisis_regulation import SpontaneousRegulation, BLOCK


def test_repetition_habituates():
    r = SpontaneousRegulation()
    rows = r.observe('a ' * (BLOCK*10))
    assert r.quiet and len(rows) == 6
    assert rows[-1]['state'] == 'REDUNDANT'
    assert r.observe('b ' * BLOCK) == []


def test_unpredictable_stream_not_permanent_novelty_reward():
    rng = random.Random(2026)
    r = SpontaneousRegulation()
    rows = r.observe(' '.join(str(rng.randrange(1000000)) for _ in range(BLOCK*15)))
    assert r.quiet and rows[-1]['state'] == 'NO_DEMONSTRATED_PROGRESS'


def test_learnable_sequence():
    r = SpontaneousRegulation()
    rows = r.observe(('one two three four five six seven eight ' * 16)*4)
    assert not r.quiet
    assert rows[-1]['state'] == 'PREDICTIVE_GAIN'
    assert rows[-1]['gain_bits'] > .15
    assert not rows[-1]['semantic_verified'] and not rows[-1]['action_authorized']
    plateau = r.observe(('one two three four five six seven eight ' * 16)*4)
    assert r.quiet and plateau[-1]['state'] == 'NO_DEMONSTRATED_PROGRESS'


def test_shift_resets_calibration():
    r = SpontaneousRegulation()
    r.observe('a ' * (BLOCK*4))
    rows = r.observe('b ' * BLOCK)
    assert rows[-1]['state'] == 'DISTRIBUTION_CHANGE_CANDIDATE'
    assert not r.quiet
    assert r.observe('b ' * BLOCK)[0]['state'] == 'CALIBRATING'


def test_empty_and_independent_sessions():
    a, b = SpontaneousRegulation(), SpontaneousRegulation()
    assert a.observe('') == []
    assert a.observe('one ' * (BLOCK-1)) == []
    assert a.observe('two')[0]['state'] == 'CALIBRATING'
    assert b.observe('two') == []


def test_real_collector_stops_future_requests(tmp_path):
    import json
    from genisis_spontaneous import collect, analyze
    calls = []
    def source(payload, port):
        calls.append(payload)
        yield json.dumps({'response': 'a ' * BLOCK, 'done': True})+'\n'
    result = collect(tmp_path/'quiet.jsonl', rounds=20, stream=source, regulated=True)
    assert result['status'] == 'QUIESCENT' and len(calls) == 6
    rows = [json.loads(s) for s in (tmp_path/'quiet.jsonl').read_text().splitlines()]
    assert sum(r['kind'] == 'response' for r in rows) == 6
    assert [r for r in rows if r['kind'] == 'regulation'][-1]['quiet']
    assert analyze(tmp_path/'quiet.jsonl')['trust'] == 'UNVERIFIED_GENERATED'
    result = collect(tmp_path/'baseline.jsonl', rounds=20, stream=source)
    assert result['status'] == 'ROUND_LIMIT' and len(calls) == 26
