"""Chronology of scoped stored positions; no raw media, clock synchronization or action."""
import hashlib
import sqlite3
from types import SimpleNamespace
from test_wave_multimodal_recall import stored, recall
from episode_chat_recall import ScopedEpisodeReader, reconstruct_chat
from wave_multimodal_recall import reconstruct_views
from wave_episode_timeline import episode_timeline

STAMP=1700000000.


def insert(path, records):
    with sqlite3.connect(path) as con:
        con.executemany('INSERT INTO hmem_nodes VALUES (?,?,?,?,?,?)',
            [(eid,scope,'ordinary',STAMP+delta,step,'private payload '+eid) for eid,scope,delta,step in records])


def test_scoped_neighbors_sorted_by_stored_time_not_step(stored):
    insert(stored,[('after','chat',2.,1),('before','chat',-1.,20),('tie','chat',0.,4),
                   ('far','chat',31.,9),('secret','private',-1.,99)])
    before=hashlib.sha256(stored.read_bytes()).digest()
    reader,ep=recall(stored)
    r=reconstruct_views(reader,ep,'chat',include_timeline=True)
    timeline=r['timeline']
    assert timeline['status']=='STORED_RECORD_NEIGHBORHOOD' and timeline['record_count']==4
    assert [g['offset_seconds'] for g in timeline['records']]==[-1.,0.,2.]
    assert timeline['records'][0]['entries']==[{'step_index':20,'selected':False}]
    assert timeline['records'][1]['entries']==[{'step_index':3,'selected':True},{'step_index':4,'selected':False}]
    assert not any(g['within_group_order_verified'] for g in timeline['records'])
    assert not timeline['same_experience_verified'] and not timeline['sensor_sync_verified']
    assert 'secret' not in repr(timeline) and 'private payload' not in repr(timeline)
    assert not r['temporal']['sequence_reconstructed']
    assert hashlib.sha256(stored.read_bytes()).digest()==before


def test_truncation_refuses_partial_sequence(stored):
    insert(stored,[(f'n{i}','chat',i/10+1, i) for i in range(16)])
    reader,ep=recall(stored)
    r=reconstruct_views(reader,ep,'chat',include_timeline=True)
    assert r['timeline']['status']=='TRUNCATED' and not r['timeline']['records']
    assert r['visual']['status']=='RECONSTRUCTED_CONSISTENT'


def test_anchor_changed_and_wrong_scope(stored):
    reader,ep=recall(stored)
    node=reader.read_reconstruction_record('ep')
    assert episode_timeline(reader,node,'private')['status']=='UNAVAILABLE'
    with sqlite3.connect(stored) as con:
        con.execute("UPDATE hmem_nodes SET step_idx=99 WHERE node_id='ep'")
    assert episode_timeline(reader,node,'chat')['status']=='ANCHOR_CHANGED'
    assert reader.read_episode_positions('other',STAMP+1)==[]


def test_invalid_neighbor_does_not_hide_root_reconstruction(stored):
    insert(stored,[('bad','chat',1.,-1)])
    reader,ep=recall(stored)
    r=reconstruct_views(reader,ep,'chat',include_timeline=True)
    assert r['timeline']['status']=='UNAVAILABLE' and not r['timeline']['records']
    assert r['visual']['status']=='RECONSTRUCTED_CONSISTENT'


def test_chat_explicit_opt_in_and_scope_switch(stored,monkeypatch):
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    kwargs=dict(default_path=stored,scope_available=lambda s:s=='chat')
    monkeypatch.setenv('BRAINNET_WAVES_MULTIMODAL_RECALL','1')
    monkeypatch.delenv('BRAINNET_WAVES_EPISODE_TIMELINE',raising=False)
    assert 'timeline' not in reconstruct_chat(host,'janela',**kwargs)['reconstruction']
    monkeypatch.setenv('BRAINNET_WAVES_EPISODE_TIMELINE','1')
    r=reconstruct_chat(host,'janela',**kwargs)
    assert 'Vizinhança cronológica' in r['reply'] and not r['dispatched']
    original=ScopedEpisodeReader.read_episode_positions
    def switch(self,*args):
        rows=original(self,*args); host._active_workspace_chat='other';return rows
    monkeypatch.setattr(ScopedEpisodeReader,'read_episode_positions',switch)
    r=reconstruct_chat(host,'janela',**kwargs)
    assert r['status']=='UNAVAILABLE' and 'reconstruction' not in r
