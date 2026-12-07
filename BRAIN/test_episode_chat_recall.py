import hashlib
import sqlite3
import sys
from threading import RLock
from types import SimpleNamespace
import pytest
from episode_chat_recall import parse_cues, reconstruct_chat, ScopedEpisodeReader


def test_parse():
    assert parse_cues('porta') == [('subject_label','porta')]
    assert parse_cues('subject=porta :: object=eixo') == [('subject','porta'),('object','eixo')]
    for bad in ('', 'scope=other', 'porta ::', 'x\ny', 'a::b::c::d::e'):
        with pytest.raises(ValueError): parse_cues(bad)


@pytest.fixture
def fixture(tmp_path,monkeypatch):
    p=tmp_path/'hmem.db'
    with sqlite3.connect(p) as c:
        c.executescript("""CREATE TABLE hmem_nodes(node_id TEXT PRIMARY KEY,session_id TEXT,context_tuple TEXT,payload_json TEXT);
        INSERT INTO hmem_nodes VALUES ('ep','chat','ordinary','PRIVATE_PAYLOAD'),('other','secret','ordinary','OTHER_PAYLOAD');""")
    calls=[]
    def row(ep='ep',scope='chat'):
        return {'scope':scope,'reference':'episode:'+ep,'unit_id':'u','source_id':'s','kind':'relation','evidence':'stored excerpt',
                'roles':{'episode':ep,'subject':'porta','object':'eixo','subject_label':'porta','predicate':'has_part','polarity':'positive','modality':'visual','evidence_ref':'e'}}
    class Index:
        rows=[row()]
        def __init__(self,path,*,read_only):
            assert read_only and path==p
        def recall_evidenced(self,scope,value,*,role,limit,source_kind):
            calls.append(scope)
            rows=[r for r in self.rows if r['roles'].get(role)==value]
            return {'scope':scope,'role':role,'value':value,'candidates':rows,'truncated':False,'status':'CANDIDATES' if rows else 'NO_MATCH'}
    monkeypatch.setitem(sys.modules,'moac_conceptual_memory',SimpleNamespace(ConceptualIndex=Index,PUBLIC_SCOPE='semantic-public',normalized=lambda s:' '.join(s.casefold().split())))
    host=SimpleNamespace(_kernel=SimpleNamespace(_runtime_task_lock=RLock()),_active_workspace_chat='chat')
    return p,host,calls,Index,row


def test_chat_real_sqlite_node_and_no_payload(fixture):
    p,h,calls,_,_=fixture
    digest=hashlib.sha256(p.read_bytes()).digest()
    r=reconstruct_chat(h,'subject=porta',default_path=p,scope_available=lambda _:True)
    assert r['status']=='RECALLED_PROPOSALS' and 'stored excerpt' in r['reply']
    assert 'PRIVATE_PAYLOAD' not in repr(r) and not r['dispatched']
    assert calls and set(calls)=={'chat'}
    assert hashlib.sha256(p.read_bytes()).digest()==digest
    assert not hasattr(h._kernel,'_kiwix_hmem')


def test_scope_tombstone_and_switch(fixture):
    p,h,calls,_,_=fixture
    assert reconstruct_chat(h,'porta',default_path=p,scope_available=lambda _:False)['status']=='UNAVAILABLE'
    assert not calls
    checks=iter([True,False])
    r=reconstruct_chat(h,'porta',default_path=p,scope_available=lambda _:next(checks))
    assert r['status']=='UNAVAILABLE' and 'stored excerpt' not in r['reply']
    h._active_workspace_chat=None
    assert reconstruct_chat(h,'porta',default_path=p,scope_available=lambda _:True)['status']=='TARGET_REQUIRED'


def test_foreign_episode_rejected(fixture):
    p,h,_,Index,row=fixture
    reader=ScopedEpisodeReader(p,'chat')
    assert reader.get_episodic_node('other') is None
    Index.rows=[row('other')]
    r=reconstruct_chat(h,'porta',default_path=p,scope_available=lambda _:True)
    assert r['status']=='UNAVAILABLE' and 'stored excerpt' not in r['reply']
    with pytest.raises(ValueError): reader.recall_concept('secret','porta',role='subject')


def test_missing_store_not_created(fixture,tmp_path):
    _,h,calls,_,_=fixture
    p=tmp_path/'missing.db'
    assert reconstruct_chat(h,'porta',default_path=p,scope_available=lambda _:True)['status']=='UNAVAILABLE'
    assert not p.exists() and not calls
