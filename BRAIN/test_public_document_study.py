"""Segmented queue: exact offsets, one source, bounded cycle and pause."""
import json
from types import SimpleNamespace
import pytest
from public_document_study import windows,checked_window,valid_document
from public_link_research import fetch_public_link,extract_html
from memory_maintenance_worker import Maintenance,Deferred
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from test_memory_maintenance import host
from test_wiki_link_extraction_r11 import URL,conn_factory

FILLER='Esta frase apresenta um exemplo descritivo de teste sem proposição categórica explícita. '
FIRST='Software é um conjunto de programas.'
LATE='Software possui módulos.'
LAST='Software consiste em instruções executáveis.'
BODY=FIRST+' '+FILLER*32+LATE+' '+FILLER*15+LAST
DOC=dict(title='Software',url='https://pt.wikipedia.org/?oldid=1234',extract=BODY)

def test_full_link_and_partition():
    row=fetch_public_link(URL,full=True,resolver=lambda h:'8.8.8.8',connection=conn_factory([],body=BODY,full=True))
    assert row['extract']==BODY and len(BODY)>2400
    assert row['reader']=='MEDIAWIKI_EXACT_DOCUMENT' and not row['truncated']
    assert len(extract_html('<h1>Software</h1><p>'+BODY+'</p>',URL,full=True)['extract'])==len(BODY)
    chunks=windows(row)
    assert 2<=len(chunks)<=8
    assert any(a>2400 and LAST in s['extract'] for a,z,s in chunks)
    assert all(z-a<=2400 and s['extract']==BODY[a:z] for a,z,s in chunks)
    assert all(chunks[i][1]<=chunks[i+1][0] for i in range(len(chunks)-1))
    with pytest.raises(ValueError):checked_window(row,chunks[0][2],1)

def test_overlong_and_incomplete_text_not_fabricated():
    body=FIRST+' '+('a'*2500)+'. '+LATE+' final fragment'
    chunks=windows({**DOC,'extract':body})
    assert len(chunks)==2
    assert [s['extract'] for _,_,s in chunks]==[FIRST,LATE]
    assert not valid_document({**DOC,'extract':'x'*14401})

def test_real_worker_late_evidence_one_source_pause_and_resume(tmp_path,monkeypatch):
    calls=[];p=tmp_path/'hmem.db'
    def fetch(url,**kw):
        calls.append(url);assert kw['full'];return DOC
    monkeypatch.setattr('public_link_research.fetch_public_link',fetch)
    w=Maintenance(host(),p,lambda:{},resource=lambda:True)
    w._research=True;w.enqueue([URL])
    assert w._queue_cycle()
    row=w.status()['queue'][0]
    assert row['segments_done']==1 and row['status']=='PENDING'
    reader=ConceptualIndex(p,read_only=True)
    sources=reader.public_sources('software')
    assert len(sources)==1 and sources[0]['extract']==BODY
    w.pause()
    with pytest.raises(Deferred):w._queue_cycle()
    assert w.status()['queue'][0]['segments_done']==1
    w._stop.clear()
    for _ in range(12):
        if w.status()['queue'][0]['status']!='PENDING':break
        assert w._queue_cycle()
    row=w.status()['queue'][0]
    assert row['segments_done']==row['segments_total'] and row['status']=='INCORPORATED'
    assert calls==[URL]
    rels=reader.query(PUBLIC_SCOPE,'software',role='subject',source_kind='public',limit=32)
    assert {r['roles']['object'] for r in rels} >= {'conjunto de programas','módulos','instruções executáveis'}
    assert len({r['source_id'] for r in rels})==1
    assert any(r['start']>2400 and reader.evidence(PUBLIC_SCOPE,r['unit_id'])==LAST for r in rels)

def test_neural_window_offset_and_clear_pending(tmp_path,monkeypatch):
    monkeypatch.setattr('public_link_research.fetch_public_link',lambda *a,**k:DOC)
    calls=[]
    def teacher(prompt,cancel):
        calls.append(prompt)
        claims=[dict(facet='structure',value='instruções executáveis',claim='As instruções executáveis integram o software.',evidence=LAST)] if LAST in prompt else []
        return SimpleNamespace(model='fixture',text=json.dumps({'claims':claims}),finish_reason='stop')
    w=Maintenance(host(),tmp_path/'hmem.db',lambda:{},resource=lambda:True,teacher=teacher)
    w._research=True;w._teacher_mode='deep';w.enqueue([URL])
    for _ in range(12):
        if w.status()['queue'][0]['status']!='PENDING':break
        assert w._queue_cycle()
    row=w.status()['queue'][0]
    assert len(calls)==row['segments_total'] and row['teacher_added']==1
    reader=ConceptualIndex(tmp_path/'hmem.db',read_only=True)
    rows=reader.query(PUBLIC_SCOPE,'software',role='entity',source_kind='public')
    assert len(rows)==1 and rows[0]['start']>2400
    assert reader.evidence(PUBLIC_SCOPE,rows[0]['unit_id'])==LAST
    assert len(reader.public_sources('software'))==1
    from concept_identity import nominate
    from concept_association import evaluate
    identity=nominate(reader,'software')
    assert identity['status']=='CANDIDATE' and identity['candidate']['source']['extract']==BODY
    state=evaluate(reader,'chat-a','software','pincel',lambda:None)
    assert any(e['kind']=='facet' and e['neighbor']=='instruções executáveis' for e in state['profiles'][0]['edges'])
    w._next_search=0
    w.enqueue([URL]);assert w._queue_cycle()
    assert w._documents
    w.clear_pending();assert not w._documents
