from visual_attention import observation_request
import gui_vision_adapter as adapter


def test_specialists_require_live_selection():
    for question, mode in [('Quais símbolos aparecem com OmniParser?', 'icons'),
                           ('Leia o texto com PaddleOCR','paddle')]:
        assert mode in observation_request(question,live=True)[1]
        assert mode not in observation_request(question+' no monitor 1')[1]
        assert observation_request('Clique aqui. '+question,live=True) is None


def test_missing_worker_and_invalid_mode(monkeypatch,tmp_path):
    monkeypatch.setattr(adapter,'PYTHON',tmp_path/'missing')
    assert not adapter.inventory()['python']
    for mode in ('icons','ocr','unknown'):
        assert adapter.analyze(None,mode,None)=={'status':'UNAVAILABLE'}
