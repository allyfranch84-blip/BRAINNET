import json
import pytest
from editor_agent import implementation_request, parse, create_files


def draft():
    return parse(json.dumps({'module':'def f(): return 1', 'tests':'from solution import f\ndef test_f(): assert f() == 1'}))


def test_intent():
    assert implementation_request('Implemente uma fila de tarefas com prioridade e testes em Python.')
    assert not implementation_request('Explique código Python')
    assert not implementation_request('Implemente código Python no arquivo existente')


def test_parse():
    d=draft()
    assert d['syntax']=='AST_VALID' and d['tests_executed'] is False
    assert [r['path'] for r in d['files']]==['solution.py','test_solution.py']
    with pytest.raises(ValueError): parse('{"module":"x=1","tests":"pass"}')
    with pytest.raises(SyntaxError): parse('{"module":"def invalid(","tests":"assert True"}')
    with pytest.raises(ValueError): parse('{"module":"x=1","module":"x=2","tests":"assert True"}')


def test_create(tmp_path):
    d=draft()
    with pytest.raises(ValueError): create_files(d,'bad',tmp_path)
    assert not list(tmp_path.iterdir())
    result=create_files(d,d['id'],tmp_path)
    assert result['status']=='FILES_CREATED' and not result['tests_executed']
    for row,path in zip(d['files'],result['paths']):
        assert (tmp_path/path).read_bytes()==row['text'].encode()
    with pytest.raises(FileExistsError): create_files(d,d['id'],tmp_path)


def test_symlink_parent(tmp_path):
    other=tmp_path/'other';other.mkdir()
    (tmp_path/'BRAINNET_GENERATED').symlink_to(other,target_is_directory=True)
    d=draft()
    with pytest.raises(ValueError): create_files(d,d['id'],tmp_path)
    assert not list(other.iterdir())
