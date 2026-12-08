"""Existing read path and real controlled-scene codec, disposable database."""
import hashlib
import json
import sqlite3
from types import SimpleNamespace
from PIL import Image, ImageDraw
import pytest
from episode_chat_recall import ScopedEpisodeReader, reconstruct_chat
from moac_conceptual_memory import ConceptualIndex
from moac_visual_codec import observe_scene
from shared_episode_recall import recall_shared_episode
from wave_multimodal_recall import reconstruct_views


@pytest.fixture
def stored(tmp_path):
    path=tmp_path/'hmem.db'
    image=Image.new('RGB',(64,48),'white')
    draw=ImageDraw.Draw(image)
    draw.rectangle((2,3,22,31),'navy')
    draw.ellipse((35,12,54,34),'orange')
    scene=observe_scene(image)
    with sqlite3.connect(path) as con:
        con.execute('CREATE TABLE hmem_nodes(node_id TEXT PRIMARY KEY,session_id TEXT,context_tuple TEXT,timestamp REAL,step_idx INT,payload_json TEXT)')
        con.execute('INSERT INTO hmem_nodes VALUES (?,?,?,?,?,?)',('ep','chat','moac-contours-1',1700000000.,3,json.dumps(scene)))
        con.execute('INSERT INTO hmem_nodes VALUES (?,?,?,?,?,?)',('other','private','moac-contours-1',1700000001.,4,json.dumps(scene)))
    index=ConceptualIndex(path)
    for modality in ('visual','text','audio'):
        text='Stored proposal '+modality
        roles={'episode':'ep','subject':'ui:window','subject_label':'janela','predicate':'has_part',
               'object':'ui:frame','polarity':'positive','modality':modality,'evidence_ref':'e:'+modality}
        index.ingest('chat',kind='document',reference='episode:ep',label='fixture',text=text,
                     proposals=[{'kind':'relation','roles':roles,'gloss':'','start':0,'end':len(text)}])
    return path


def recall(path):
    reader=ScopedEpisodeReader(path,'chat')
    episode=recall_shared_episode(reader,'chat',[('subject_label','janela')])['episode']
    return reader,episode


def test_controlled_reconstruction_and_stored_time(stored):
    before=hashlib.sha256(stored.read_bytes()).digest()
    reader,episode=recall(stored)
    r=reconstruct_views(reader,episode,'chat')
    assert r['status']=='PARTIAL_RECONSTRUCTION'
    assert r['visual']['status']=='RECONSTRUCTED_CONSISTENT' and r['visual']['size']==[64,48]
    assert not r['visual']['original_pixels_verified'] and not r['visual']['image_delivered']
    assert r['semantic']['modalities']=={'visual':1,'text':1,'audio':1}
    assert r['audio']=={'status':'NOT_RECONSTRUCTED','proposal_references':1}
    assert r['temporal']['step_index']==3 and r['temporal']['recorded_at_unix']==1700000000.
    assert not r['temporal']['sensor_acquisition_verified'] and not r['temporal']['sequence_reconstructed']
    assert 'png_base64' not in repr(r) and not r['execution_authorized']
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_private_episode_and_wrong_scope(stored):
    reader,ep=recall(stored)
    assert reader.read_reconstruction_record('other') is None
    assert reconstruct_views(reader,ep,'private')['status']=='UNAVAILABLE'


@pytest.mark.parametrize('payload,context,expected',[
    ('not-json','moac-contours-1','INVALID_STORED_SCENE'),
    ('x'*262145,'moac-contours-1','PAYLOAD_LIMIT'),
    ('private arbitrary payload','ordinary','UNAVAILABLE'),
    ('{}','moac-contours-1','INVALID_STORED_SCENE')])
def test_payload_bounds_and_context(stored,payload,context,expected):
    with sqlite3.connect(stored) as con:
        con.execute('UPDATE hmem_nodes SET payload_json=?,context_tuple=? WHERE node_id=?',(payload,context,'ep'))
    reader,ep=recall(stored)
    assert reconstruct_views(reader,ep,'chat')['visual']['status']==expected
    if context=='ordinary': assert 'payload' not in reader.read_reconstruction_record('ep')


def test_corrupted_descriptors_abstain(stored):
    reader,ep=recall(stored)
    scene=reader.read_reconstruction_record('ep')['payload']
    scene['parts'][0]['area']+=1
    with sqlite3.connect(stored) as con:
        con.execute('UPDATE hmem_nodes SET payload_json=? WHERE node_id=?',(json.dumps(scene),'ep'))
    assert reconstruct_views(reader,ep,'chat')['visual']['status']=='INCONSISTENT_RECONSTRUCTION'


def test_missing_evidence_and_invalid_time(stored):
    reader,ep=recall(stored)
    ep['semantic'].pop()
    assert reconstruct_views(reader,ep,'chat')['status']=='UNAVAILABLE'
    with sqlite3.connect(stored) as con:
        con.execute("UPDATE hmem_nodes SET timestamp=-1,step_idx=-1 WHERE node_id='ep'")
    reader,ep=recall(stored)
    assert reconstruct_views(reader,ep,'chat')['temporal']=={'status':'UNAVAILABLE'}


def test_existing_chat_opt_in(stored,monkeypatch):
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    kwargs=dict(default_path=stored,scope_available=lambda s:s=='chat')
    monkeypatch.delenv('BRAINNET_WAVES_MULTIMODAL_RECALL',raising=False)
    assert 'reconstruction' not in reconstruct_chat(host,'janela',**kwargs)
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    r=reconstruct_chat(host,'janela',**kwargs)
    assert r['reconstruction']['visual']['status']=='RECONSTRUCTED_CONSISTENT'
    assert 'imagem não exibida' in r['reply'] and 'sequência sensorial não reconstruída' in r['reply']
    assert not r['dispatched']


def test_scope_switch_during_reconstruction(stored,monkeypatch):
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    original=ScopedEpisodeReader.read_reconstruction_record
    def switch(self,eid):
        node=original(self,eid)
        host._active_workspace_chat='other'
        return node
    monkeypatch.setattr(ScopedEpisodeReader,'read_reconstruction_record',switch)
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    r=reconstruct_chat(host,'janela',default_path=stored,scope_available=lambda s:True)
    assert r['status']=='UNAVAILABLE' and 'reconstruction' not in r


def _task_budget():
    import time
    from threading import Event
    from adaptive_resource_controller import SharedTaskBudget, ExecutionLimits
    return SharedTaskBudget('episode-test','BALANCED',time.monotonic()+60,Event(),
                            ExecutionLimits(1,0,0,0))


def test_cancelled_task_never_opens_reader(stored,monkeypatch):
    from adaptive_resource_controller import current_task_budget
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    budget=_task_budget()
    budget.cancellation_event.set()
    def forbidden(*args,**kwargs):
        pytest.fail('cancelled task attempted database read')
    monkeypatch.setattr(ScopedEpisodeReader,'__init__',forbidden)
    token=current_task_budget.set(budget)
    try:
        r=reconstruct_chat(host,'janela',default_path=stored,scope_available=lambda s:True)
        assert r['status']=='BUDGET_EXHAUSTED' and 'reconstruction' not in r
    finally:
        current_task_budget.reset(token)


def test_cancel_after_recall_skips_reconstruction(stored,monkeypatch):
    import shared_episode_recall as shared
    import wave_multimodal_recall as multimodal
    from adaptive_resource_controller import current_task_budget
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    budget=_task_budget()
    original=shared.recall_shared_episode
    def cancel(*args,**kwargs):
        result=original(*args,**kwargs)
        budget.cancellation_event.set()
        return result
    def forbidden(*args,**kwargs):
        pytest.fail('cancelled task attempted reconstruction')
    monkeypatch.setattr(shared,'recall_shared_episode',cancel)
    monkeypatch.setattr(multimodal,'reconstruct_views',forbidden)
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    token=current_task_budget.set(budget)
    try:
        r=reconstruct_chat(host,'janela',default_path=stored,scope_available=lambda s:True)
        assert r['status']=='BUDGET_EXHAUSTED' and 'Stored proposal' not in r['reply']
    finally:
        current_task_budget.reset(token)


def test_cancel_during_reconstruction_discards_payload(stored,monkeypatch):
    from adaptive_resource_controller import current_task_budget
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    budget=_task_budget()
    original=ScopedEpisodeReader.read_reconstruction_record
    def cancel(self,eid):
        result=original(self,eid)
        budget.cancellation_event.set()
        return result
    monkeypatch.setattr(ScopedEpisodeReader,'read_reconstruction_record',cancel)
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    token=current_task_budget.set(budget)
    try:
        r=reconstruct_chat(host,'janela',default_path=stored,scope_available=lambda s:True)
        assert r['status']=='BUDGET_EXHAUSTED'
        assert 'reconstruction' not in r and 'visual' not in r
    finally:
        current_task_budget.reset(token)


def test_scope_revalidated_before_delivery(stored,monkeypatch):
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    calls=[]
    def scope_available(scope):
        calls.append(scope)
        return len(calls)<4
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    before=hashlib.sha256(stored.read_bytes()).digest()
    r=reconstruct_chat(host,'janela',default_path=stored,scope_available=scope_available)
    assert calls==['chat']*4 and r['status']=='UNAVAILABLE'
    assert 'reconstruction' not in r and 'Stored proposal' not in r['reply']
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_changed_task_context_discards_reconstruction(stored,monkeypatch):
    from adaptive_resource_controller import current_task_budget
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    original=ScopedEpisodeReader.read_reconstruction_record
    def switch(self,eid):
        result=original(self,eid)
        current_task_budget.set(_task_budget())
        return result
    monkeypatch.setattr(ScopedEpisodeReader,'read_reconstruction_record',switch)
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    token=current_task_budget.set(_task_budget())
    try:
        r=reconstruct_chat(host,'janela',default_path=stored,scope_available=lambda s:True)
        assert r['status']=='UNAVAILABLE' and 'reconstruction' not in r
    finally:
        current_task_budget.reset(token)

 
@pytest.mark.parametrize('cue,expected',[('janela','OBSERVED'),('inexistente-fixture','EMPTY')])
def test_real_scoped_read_publishes_existing_wave_interval(stored,monkeypatch,cue,expected):
    import json
    from temporal_evidence import TemporalEvidence
    from wave_task_context import wave_task
    bus=TemporalEvidence()
    kernel=SimpleNamespace(vsa=SimpleNamespace(wave_monitor=SimpleNamespace(temporal=bus)))
    host=SimpleNamespace(_kernel=kernel,_active_workspace_chat='chat')
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    before=hashlib.sha256(stored.read_bytes()).digest()
    @wave_task
    def command():
        return reconstruct_chat(host,cue,default_path=stored,scope_available=lambda s:True)
    r=command()
    assert r['status']==('RECALLED_PROPOSALS' if expected=='OBSERVED' else 'NO_MATCH')
    snap=bus.snapshot()
    assert snap['channels']['hmem_recall']['status']==expected
    assert snap['task_correlation']['scoped_receipts']==1
    assert snap['task_correlation']['contexts']==1
    assert not snap['action_authorized']
    serialized=json.dumps(snap)
    assert 'Stored proposal' not in serialized and cue not in serialized
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_cancelled_read_reports_cancelled_interval_without_payload(stored,monkeypatch):
    from temporal_evidence import TemporalEvidence
    from adaptive_resource_controller import current_task_budget
    import shared_episode_recall as shared
    bus=TemporalEvidence()
    host=SimpleNamespace(_kernel=SimpleNamespace(vsa=SimpleNamespace(
        wave_monitor=SimpleNamespace(temporal=bus))),_active_workspace_chat='chat')
    budget=_task_budget()
    original=shared.recall_shared_episode
    def cancel(*args,**kwargs):
        r=original(*args,**kwargs)
        budget.cancellation_event.set()
        return r
    monkeypatch.setattr(shared,'recall_shared_episode',cancel)
    token=current_task_budget.set(budget)
    try:
        r=reconstruct_chat(host,'janela',default_path=stored,scope_available=lambda s:True)
        assert r['status']=='BUDGET_EXHAUSTED' and 'reconstruction' not in r
        assert bus.snapshot()['channels']['hmem_recall']['status']=='CANCELLED'
    finally:current_task_budget.reset(token)
