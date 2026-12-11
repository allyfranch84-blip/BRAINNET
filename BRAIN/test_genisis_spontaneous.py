import json
import random
import pytest
from genisis_spontaneous import collect, analyze, predictability


def stream(payload, port):
    yield json.dumps({'thinking':'unverified', 'response':'a b ' * 30, 'done':False})+'\n'
    yield json.dumps({'response':'', 'done':True})+'\n'


def test_archive_and_continuation(tmp_path):
    p = tmp_path/'session.jsonl'
    r = collect(p, rounds=2, stream=stream)
    assert r['completed_rounds'] == 2
    rows = [json.loads(s) for s in p.read_text().splitlines()]
    assert rows[0]['trust'] == 'UNVERIFIED_GENERATED'
    assert 'unverified' in rows[2]['raw']
    assert rows[4]['payload']['prompt'].endswith('a b ' * 30)
    assert analyze(p)['statistics']['status'] == 'MEASURED'
    assert not analyze(p)['statistics']['learning_verified']


def test_no_overwrite(tmp_path):
    p = tmp_path/'session.jsonl'
    p.write_text('original')
    with pytest.raises(FileExistsError):
        collect(p, stream=stream)
    assert p.read_text() == 'original'


@pytest.mark.parametrize('kwargs', [{'port':80},{'rounds':101},{'seconds':3601},{'tokens':257}])
def test_budget(tmp_path, kwargs):
    with pytest.raises(ValueError):
        collect(tmp_path/'session.jsonl', stream=stream, **kwargs)


def test_partial_stream_retained(tmp_path):
    def partial(*args):
        yield '{"response":"partial","done":false}\n'
    p = tmp_path/'session.jsonl'
    assert collect(p, stream=partial)['status'] == 'INCOMPLETE_RESPONSE'
    assert 'partial' in p.read_text()


def test_stop(tmp_path):
    def stopped(*args):
        raise KeyboardInterrupt
        yield
    assert collect(tmp_path/'session.jsonl', stream=stopped)['status'] == 'STOPPED'


def test_empty(tmp_path):
    def blank(*args):
        yield '{"response":"","done":true}\n'
    assert collect(tmp_path/'session.jsonl', stream=blank)['status'] == 'NO_TEXT'


def test_repeat_is_predictable_not_verified():
    words = list('a b c d e f g h'.split())*100
    ordered = predictability(' '.join(words))
    random.Random(7).shuffle(words)
    shuffled = predictability(' '.join(words))
    assert ordered['predictive_gain_bits'] > 2
    assert abs(shuffled['predictive_gain_bits']) < .2
    assert not ordered['semantic_verified'] and not ordered['learning_verified']


def test_error_detail_preserved(tmp_path):
    def missing(*args):
        raise RuntimeError('HTTP_404: model not found')
        yield
    p = tmp_path/'session.jsonl'
    r = collect(p, stream=missing)
    assert r['status'] == 'ERROR_RuntimeError'
    assert r['error_detail'] == 'HTTP_404: model not found'
    assert json.loads(p.read_text().splitlines()[-1])['error_detail'] == r['error_detail']
