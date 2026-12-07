"""Existing SQLite index and explicit chat read path, disposable synthetic data."""
import hashlib
import sqlite3
from types import SimpleNamespace
from episode_chat_recall import reconstruct_chat, ScopedEpisodeReader
from moac_conceptual_memory import ConceptualIndex
from shared_episode_recall import recall_shared_episode


def test_real_storage_crossmodal_reference_and_scope(tmp_path,monkeypatch):
    p=tmp_path/'hmem.db'
    with sqlite3.connect(p) as con:
        con.execute('CREATE TABLE hmem_nodes(node_id TEXT PRIMARY KEY,session_id TEXT,context_tuple TEXT)')
        con.execute("INSERT INTO hmem_nodes VALUES ('ep','chat','ordinary')")
    index=ConceptualIndex(p)
    def ingest(scope,ref,modality,subject,label):
        text='Synthetic '+modality+' evidence '+scope
        roles={'subject':subject,'object':'ui:frame','predicate':'has_part','polarity':'positive',
               'modality':modality,'evidence_ref':'e:'+modality,'subject_label':label,'object_label':'moldura'}
        if ref=='episode:ep': roles['episode']='ep'
        index.ingest(scope,kind='document',reference=ref,label='fixture',text=text,
            proposals=[{'kind':'relation','roles':roles,'gloss':'','start':0,'end':len(text)}])
    ingest('chat','episode:ep','visual','ui:window','janela')
    ingest('chat','episode:ep','text','ui:window','janela')
    ingest('chat','document:related','structural','ui:window','interface')
    ingest('chat','document:distractor','structural','building:window','janela')
    ingest('other','document:private','structural','ui:window','janela')
    before=hashlib.sha256(p.read_bytes()).hexdigest()
    reader=ScopedEpisodeReader(p,'chat')
    args=(reader,'chat',[('subject_label','janela')])
    baseline=recall_shared_episode(*args)
    selected=recall_shared_episode(*args,expand_label_anchors=True)
    assert baseline['related']['status']=='NO_CANONICAL_CUE'
    assert selected['episode']==baseline['episode']
    assert [r['reference'] for r in selected['related']['references']]==['document:related']
    assert {r['modality'] for r in selected['episode']['multimodal']['evidence']}=={'visual','text'}
    host=SimpleNamespace(_kernel=SimpleNamespace(),_active_workspace_chat='chat')
    monkeypatch.setenv('BRAINNET_WAVES_SUPRAMODAL_RECALL','1')
    r=reconstruct_chat(host,'janela',default_path=p,scope_available=lambda s:s=='chat')
    assert r['status']=='RECALLED_PROPOSALS' and not r['dispatched']
    assert selected['related']['references'][0]['unit_id'] in r['reply']
    assert 'document:private' not in repr(selected) and 'document:distractor' not in repr(selected)
    assert hashlib.sha256(p.read_bytes()).hexdigest()==before
