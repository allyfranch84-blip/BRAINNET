import io,json
import pytest
import workspace_chat_archive as archive
from research_sources import wikipedia_extracts, research_term, format_research

@pytest.fixture(autouse=True)
def isolated(monkeypatch,tmp_path):
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))

def messages():
    return [{'id':'a','role':'user','text':'Pergunta'},{'id':'b','role':'ai','text':'Resposta'}]

def test_open_or_resave_does_not_reorder(monkeypatch):
    times=iter([1,2,3])
    monkeypatch.setattr(archive,'time',lambda:next(times))
    archive.save('a',messages())
    archive.save('b',messages())
    assert archive.save('a',archive.load('a'))['changed'] is False
    assert [r['id'] for r in archive.listing()]==['b','a']
    archive.save('a',messages()+[{'role':'user','text':'nova'}])
    assert [r['id'] for r in archive.listing()]==['a','b']

def test_empty_welcome_is_not_a_saved_chat():
    assert not archive.save('new',[{'role':'ai','text':'BRAINNET pronta.'}])['changed']
    assert not archive.listing()

def test_folders_fork_and_soft_delete_preserve_original():
    archive.save('a',messages())
    folder=archive.create_folder('Estudos')['id']
    archive.move('a',folder)
    key=archive.fork('a',0)['id']
    assert archive.load(key)==messages()[:1]
    assert archive.load('a')==messages()
    branch=next(x for x in archive.listing() if x['id']==key)
    assert branch['folder_id']==folder and branch['parent_id']=='a'
    archive.delete('a')
    assert [x['id'] for x in archive.listing()]==[key]
    with pytest.raises(ValueError):archive.save('a',messages())
    assert not archive.recall('Resposta')
    assert archive.load(key)==messages()[:1]

def test_actual_extracts_and_revision_link():
    payload={'query':{'pages':[{'pageid':42,'index':1,'title':'Dom Pedro I','extract':'Primeiro imperador do Brasil.','revisions':[{'revid':123}]}]}}
    def opener(req,timeout):
        assert 'prop=extracts%7Crevisions' in req.full_url
        return io.BytesIO(json.dumps(payload).encode())
    rows=wikipedia_extracts(research_term('Quem foi Dom Pedro I?'),opener=opener)
    result=format_research(rows)
    assert 'Primeiro imperador do Brasil.' in result and 'oldid=123' in result
    assert 'avaliação independente' in result

def test_research_route_precedes_minimal_guard():
    from test_v97r22_production import make_bridge
    from unittest.mock import Mock
    b=make_bridge();b._kernel.minimal_mode=True
    b._readonly_research=Mock(return_value={'status':'SOURCES_FOUND','reply':'ok'})
    assert b._send_command_impl('/pesquise Quem foi Dom Pedro I?')['status']=='SOURCES_FOUND'
    b._readonly_research.assert_called_once_with('Quem foi Dom Pedro I?')


def test_assistant_only_records_are_preserved_and_recalled():
    records=[{'role':'ai','text':'BRAINNET pronta.'},
             {'role':'ai','text':'Relatório de memória semântica'}]
    assert archive.save('report',records)['changed']
    assert archive.load('report')==records
    assert archive.recall('semântica')[0]['id']=='report'
    assert not archive.save('report',records)['changed']
    single=[{'role':'ai','text':'Auditoria concluída'}]
    assert archive.save('single',single)['changed']
    assert archive.load('single')==single


def test_empty_draft_does_not_create_archive_entry():
    assert archive.save('empty',[])['changed'] is False
    assert archive.load('empty')==[]
    assert archive.listing()==[]


def test_delete_folder_keeps_chats_and_fork_metadata():
    archive.save('a',messages())
    folder=archive.create_folder('Estudos')['id']
    archive.move('a',folder)
    branch=archive.fork('a',0)['id']
    before={r['id']:r for r in archive.listing()}
    assert archive.delete_folder(folder)['detached']==2
    assert not archive.folders()
    after={r['id']:r for r in archive.listing()}
    assert set(before)==set(after)
    assert all(after[k]['updated']==before[k]['updated'] and after[k]['folder_id'] is None for k in after)
    assert after[branch]['parent_id']=='a'
    assert archive.load('a')==messages()
    assert archive.load(branch)==messages()[:1]
    with pytest.raises(ValueError):archive.delete_folder(folder)
