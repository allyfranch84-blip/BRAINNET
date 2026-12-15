"""Disposable HMEM fixture, real acquisition producers with controlled devices."""
import hashlib
import sqlite3
from types import SimpleNamespace
import pytest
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


@pytest.mark.parametrize('change',['window','episode','budget'])
def test_changed_context_before_commit_never_persists(stored,monkeypatch,change):
    from adaptive_resource_controller import current_task_budget
    from test_wave_multimodal_recall import _task_budget
    f=Fixture();budget=_task_budget()
    original=memory.acquire_pair
    def after_capture(*args,**kwargs):
        receipt=original(*args,**kwargs)
        assert receipt['status']=='HOST_PAIR_OBSERVED'
        if change=='window':f.app['hwnd']=99
        elif change=='episode':
            with sqlite3.connect(stored) as con:
                con.execute("UPDATE hmem_nodes SET step_idx=9 WHERE node_id='ep'")
        else:budget.cancellation_event.set()
        return receipt
    monkeypatch.setattr(memory,'acquire_pair',after_capture)
    token=current_task_budget.set(budget)
    try:
        r=capture(stored,f)
        assert r['status']==('BUDGET_EXHAUSTED' if change=='budget' else 'CONTEXT_CHANGED')
        assert not r['persisted']
        assert recall(stored)['status']=='NO_STORED_ACQUISITIONS'
    finally:current_task_budget.reset(token)


def test_cancelled_before_capture_never_reads_device(stored):
    from adaptive_resource_controller import current_task_budget
    from test_wave_multimodal_recall import _task_budget
    f=Fixture();budget=_task_budget();budget.cancellation_event.set()
    token=current_task_budget.set(budget)
    try:
        assert capture(stored,f)['status']=='BUDGET_EXHAUSTED'
        f.capture.assert_not_called()
        f.backend.PyAudio.assert_not_called()
    finally:current_task_budget.reset(token)


def test_reconstruction_av_uses_same_selected_anchor(stored,monkeypatch):
    assert capture(stored)['persisted']
    from test_wave_multimodal_recall import recall as selected
    from wave_multimodal_recall import reconstruct_views
    reader,episode=selected(stored)
    original=reader.read_reconstruction_record
    def moved(eid):
        node=original(eid)
        with sqlite3.connect(stored) as con:
            con.execute("UPDATE hmem_nodes SET step_idx=99 WHERE node_id='ep'")
        return node
    monkeypatch.setattr(reader,'read_reconstruction_record',moved)
    r=reconstruct_views(reader,episode,'chat',include_acquisitions=True)
    assert r['acquisitions']['status']=='ANCHOR_CHANGED'
    assert r['acquisitions']['records']==[]



def test_integrated_host_reconstruction_reads_existing_views_without_capture(stored,monkeypatch):
    assert capture(stored)['persisted']
    import wave_av_acquisition
    def forbidden(*a,**k):pytest.fail('recall must not capture audio or image')
    monkeypatch.setattr(memory,'acquire_pair',forbidden)
    monkeypatch.setattr(wave_av_acquisition,'acquire_pair',forbidden)
    for flag in ('BRAINNET_WAVES_MULTIMODAL_RECALL','BRAINNET_WAVES_EPISODE_TIMELINE',
                 'BRAINNET_WAVES_AV_MEMORY','BRAINNET_WAVES_MEMORY_OUTLINE'):
        monkeypatch.delenv(flag,raising=False)
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    kwargs=dict(default_path=stored,scope_available=lambda s:s=='chat',integrated=True)
    before=hashlib.sha256(stored.read_bytes()).digest()
    r=reconstruct_chat(host,'janela',**kwargs)
    assert r['status']=='RECALLED_PROPOSALS'
    v=r['reconstruction']
    assert v['visual']['status']=='RECONSTRUCTED_CONSISTENT'
    assert v['timeline']['status']=='STORED_RECORD_NEIGHBORHOOD'
    assert v['acquisitions']['status']=='STORED_ACQUISITIONS'
    assert not v['acquisitions']['sensor_sync_verified'] and not v['execution_authorized']
    assert 'visual' not in r and not r['dispatched']
    assert '1 pares sequenciais, 0 somente visuais' in r['reply']
    monkeypatch.setenv('BRAINNET_WAVES_AV_MEMORY','0')
    assert 'acquisitions' not in reconstruct_chat(host,'janela',**kwargs)['reconstruction']
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','0')
    assert 'reconstruction' not in reconstruct_chat(host,'janela',**kwargs)
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_integrated_host_command_selects_existing_multimodal_reader():
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call)
           and isinstance(n.func,ast.Name) and n.func.id=='reconstruct_chat']
    assert len(calls)==1
    assert any(k.arg=='integrated' and isinstance(k.value,ast.Constant)
               and k.value.value is True for k in calls[0].keywords)
