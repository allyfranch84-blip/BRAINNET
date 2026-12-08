"""Disposable HMEM fixture, real acquisition producers with controlled devices."""
import hashlib
import sqlite3
from types import SimpleNamespace
from episode_chat_recall import ScopedEpisodeReader, reconstruct_chat
from moac_conceptual_memory import ConceptualIndex
from test_wave_av_acquisition import Fixture
from test_wave_multimodal_recall import stored
import wave_av_memory as memory


def capture(path, f=None, scope='chat', eid='ep', live=lambda:True):
    f=f or Fixture()
    return memory.capture_and_store(ScopedEpisodeReader(path,scope),scope,eid,
        authorized=lambda:f.permission,scope_live=live,
        visual_args=dict(app=f.app,roi=(0,0,64,64),context=lambda:f.app,
                         capture=f.capture,process_started=lambda pid:1.),
        backend=f.backend,clock=lambda:f.now,wall_clock=lambda:1700000100.)


def recall(path,scope='chat',eid='ep'):
    return memory.recall_acquisitions(ScopedEpisodeReader(path,scope),scope,eid)


def test_store_and_read_with_relative_intervals(stored):
    assert recall(stored)['status']=='NO_STORED_ACQUISITIONS'
    assert capture(stored)=={'status':'STORED_METADATA','persisted':True,'execution_authorized':False,'events':2}
    before=hashlib.sha256(stored.read_bytes()).digest()
    r=recall(stored);record=r['records'][0];v,a=record['events']
    assert r['status']=='STORED_ACQUISITIONS' and v['started']==0
    assert v['ended']<=a['started']<=a['ended']<.1
    assert a['metrics']['sample_duration_ms']==100 and record['recorded_at_unix']==1700000100.
    assert not r['sensor_sync_verified'] and not r['same_experience_verified']
    assert record['missing_sources']==[] and 'png_base64' not in repr(r)
    assert hashlib.sha256(stored.read_bytes()).digest()==before
    assert recall(stored,'private','ep')['status']=='UNAVAILABLE'


def test_permission_and_revocation_never_store(stored):
    f=Fixture();f.permission=False
    before=hashlib.sha256(stored.read_bytes()).digest()
    assert capture(stored,f)['status']=='AUTHORIZATION_REQUIRED'
    f.capture.assert_not_called()
    f.permission=True
    def revoke(frames):
        f.permission=False;return f.pcm(frames)
    f.stream.read.side_effect=revoke
    assert not capture(stored,f)['persisted']
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_capacity_and_partial(stored,monkeypatch):
    monkeypatch.setattr(memory,'MAX_SCOPE',1)
    f=Fixture();f.stream.read.side_effect=lambda frames:b'\x00'
    assert capture(stored,f)['persisted']
    assert recall(stored)['records'][0]['missing_sources']==['audio_output']
    other=Fixture();assert capture(stored,other)['status']=='CAPACITY_LIMIT'
    other.capture.assert_not_called()


def test_cleanup_only_selected_scope(stored):
    assert capture(stored)['persisted'] and capture(stored,scope='private',eid='other')['persisted']
    ConceptualIndex(stored).delete_scope('chat')
    assert recall(stored)['status']=='NO_STORED_ACQUISITIONS'
    assert recall(stored,'private','other')['status']=='STORED_ACQUISITIONS'


def test_corrupt_or_overlimit_receipt_is_not_returned(stored):
    assert capture(stored)['persisted']
    with sqlite3.connect(stored) as con:
        con.execute('UPDATE hmem_wave_av_receipts SET receipt=?',('x'*2049,))
    assert recall(stored)['status']=='UNAVAILABLE' and not recall(stored)['records']


def test_chat_read_opt_in_never_captures(stored,monkeypatch):
    assert capture(stored)['persisted']
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    kwargs=dict(default_path=stored,scope_available=lambda s:s=='chat')
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    monkeypatch.delenv('BRAINNET_WAVES_AV_MEMORY',raising=False)
    assert 'acquisitions' not in reconstruct_chat(host,'janela',**kwargs)['reconstruction']
    monkeypatch.setenv('BRAINNET_WAVES_AV_MEMORY','1')
    before=hashlib.sha256(stored.read_bytes()).digest()
    r=reconstruct_chat(host,'janela',**kwargs)
    assert r['reconstruction']['acquisitions']['status']=='STORED_ACQUISITIONS'
    assert not r['dispatched'] and 'Métricas de aquisição vinculadas' in r['reply']
    assert '1 pares sequenciais, 0 somente visuais' in r['reply']
    assert 'não atribuído à janela' in r['reply']
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_context_change_during_audio_cannot_persist(stored):
    f=Fixture()
    before=hashlib.sha256(stored.read_bytes()).digest()
    def changed(frames):
        f.app['hwnd']=99
        return f.pcm(frames)
    f.stream.read.side_effect=changed
    r=capture(stored,f)
    assert r['status']=='CONTEXT_CHANGED' and not r['persisted']
    assert recall(stored)['status']=='NO_STORED_ACQUISITIONS'
    assert hashlib.sha256(stored.read_bytes()).digest()==before
