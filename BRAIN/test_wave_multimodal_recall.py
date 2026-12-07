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
