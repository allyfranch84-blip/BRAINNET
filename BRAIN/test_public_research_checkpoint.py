"""Real SQLite restart, replay and corrupt-checkpoint tests; no network."""
import json
import sqlite3
import pytest
from memory_maintenance_worker import Maintenance,Deferred
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from public_research_checkpoint import TABLE
from test_memory_maintenance import host
from test_public_document_study import DOC,URL,LAST,BODY

def worker(p,**kw):
    return Maintenance(host(),p,lambda:{},resource=lambda:True,**kw)

def test_queue_restart_no_automatic_network(tmp_path):
    p=tmp_path/'hmem.db';w=worker(p)
    assert not p.exists()
    assert w.enqueue(['Software',URL])['queue_persistent']
    w2=worker(p,lookup=lambda *a,**k:pytest.fail('unexpected network'))
    assert w2.status()['queue']==w.status()['queue']
    assert not w2.status()['running'] and not w2.status()['research']
    assert not w2._queue_cycle()
    assert w2.enqueue(['Software'])['queue']==w.status()['queue']
    assert not w2.clear_pending()['queue']
    assert not worker(p).status()['queue']

def test_document_resume_original_source_and_no_refetch(tmp_path,monkeypatch):
    p=tmp_path/'hmem.db';calls=[]
    def fetch(*a,**k):calls.append(1);return DOC
    monkeypatch.setattr('public_link_research.fetch_public_link',fetch)
    w=worker(p);w._research=True;w.enqueue([URL]);assert w._queue_cycle()
    assert w.status()['queue'][0]['segments_done']==1
    w2=worker(p)
    assert w2.status()['queue'][0]['segments_done']==1 and not w2.status()['research']
    w2._research=True
    for _ in range(12):
        if w2.status()['queue'][0]['status']!='PENDING':break
        assert w2._queue_cycle()
    row=w2.status()['queue'][0]
    assert row['status']=='INCORPORATED' and row['segments_done']==row['segments_total']
    assert calls==[1]
    reader=ConceptualIndex(p,read_only=True)
    assert len(reader.public_sources('software'))==1
    assert reader.public_sources('software')[0]['extract']==BODY
    assert any(reader.evidence(PUBLIC_SCOPE,r['unit_id'])==LAST for r in reader.query(PUBLIC_SCOPE,'software',role='subject'))
    w3=worker(p);w3._research=True
    assert not w3._queue_cycle() and calls==[1]

def test_replay_window_after_interrupted_checkpoint_is_idempotent(tmp_path,monkeypatch):
    p=tmp_path/'hmem.db'
    monkeypatch.setattr('public_link_research.fetch_public_link',lambda *a,**k:DOC)
    w=worker(p);w._research=True;w.enqueue([URL]);w._queue_cycle()
    with sqlite3.connect(p) as con:
        old=con.execute('SELECT payload FROM '+TABLE).fetchone()[0]
    # Commit another window, then restore the earlier cursor to simulate the
    # crash gap between the unit commit and its durable cursor update.
    w._queue_cycle()
    reader=ConceptualIndex(p,read_only=True)
    before={r['unit_id'] for r in reader.query(PUBLIC_SCOPE,'software',role='subject')}
    with sqlite3.connect(p) as con:con.execute('UPDATE '+TABLE+' SET payload=?',(old,))
    w2=worker(p);w2._research=True;assert w2._queue_cycle()
    after={r['unit_id'] for r in reader.query(PUBLIC_SCOPE,'software',role='subject')}
    assert before==after
    assert w2.status()['queue'][0]['segments_done']==2

def test_corrupt_checkpoint_preserved_and_blocks_mutation(tmp_path):
    p=tmp_path/'hmem.db';w=worker(p);w.enqueue([URL])
    with sqlite3.connect(p) as con:con.execute('UPDATE '+TABLE+' SET payload=?',('not json',))
    w2=worker(p)
    assert w2.status()['queue_error']=='QUEUE_STORAGE_UNAVAILABLE'
    assert not w2.status()['queue_persistent']
    assert not w2.enqueue([URL])['ok'] and not w2.clear_pending()['ok']
    assert not w2.start('reduced',True)['ok']
    with sqlite3.connect(p) as con:assert con.execute('SELECT payload FROM '+TABLE).fetchone()[0]=='not json'

def test_network_attempt_budget_survives_restart(tmp_path,monkeypatch):
    p=tmp_path/'hmem.db';calls=[]
    def fail(*a,**k):calls.append(1);raise OSError('offline')
    monkeypatch.setattr('public_link_research.fetch_public_link',fail)
    w=worker(p);w.enqueue([URL])
    for _ in range(3):
        w=worker(p);w._research=True;assert w._queue_cycle()
    w=worker(p);w._research=True
    assert w.status()['queue'][0]['status']=='NETWORK_ERROR'
    assert not w._queue_cycle() and len(calls)==3

def test_interrupted_neural_receipt_not_replayed_as_success(tmp_path):
    p=tmp_path/'hmem.db';w=worker(p);w.enqueue([URL])
    with sqlite3.connect(p) as con:
        payload=json.loads(con.execute('SELECT payload FROM '+TABLE).fetchone()[0])
        payload['queue'][0]['teacher_status']='TEACHER_RUNNING'
        con.execute('UPDATE '+TABLE+' SET payload=?',(json.dumps(payload),))
    assert worker(p).status()['queue'][0]['teacher_status']=='TEACHER_INTERRUPTED'
