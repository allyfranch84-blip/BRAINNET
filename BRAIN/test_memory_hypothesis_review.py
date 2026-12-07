"""Durable question investigation with disposable real H-MEM; no network."""
from contextlib import closing
import pytest
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from memory_maintenance import step,TABLE
from memory_hypothesis_review import nominate,investigate,REVIEW_TABLE
from memory_maintenance_worker import Maintenance,Deferred
from test_memory_exploration import ingest
from test_memory_maintenance import originals,host


def fixture(tmp_path):
    p=tmp_path/'hmem.db';i=ConceptualIndex(p)
    ingest(i,'Árvore',101,[('has_part','raízes'),('is_a','planta')])
    ingest(i,'Rede',102,[('has_function','distribuir informação')])
    cursor=prune=explore=''
    for _ in range(8):
        r=step(i,cursor,prune,cap=12,exploration_cursor=explore)
        cursor,prune,explore=r['cursor'],r['prune_cursor'],r['exploration_cursor']
    job,_=nominate(ConceptualIndex(p,read_only=True))
    assert job and job['query']=='raízes distribuir informação'
    return p,i,job


def source(body='Raízes são uma metáfora para distribuir informação, mas a eficiência não foi demonstrada.',rev=103,title='Redes experimentais'):
    return dict(title=title,extract=body,url='https://pt.wikipedia.org/?oldid='+str(rev))


def test_third_source_persistent_unverified_and_no_alias(tmp_path):
    p,i,job=fixture(tmp_path)
    result=investigate(i,job,[source()])
    assert result['status']=='CO_MENTION_UNVERIFIED'
    reopened=ConceptualIndex(p,read_only=True)
    assert nominate(reopened)[0] is None
    edges=[e for e in reopened.graph(PUBLIC_SCOPE)['edges'] if e.get('status')=='COMPOSITION_QUESTION']
    assert len(edges)==2
    for e in edges:
        review=e['investigation']
        assert review['status']=='CO_MENTION_UNVERIFIED'
        assert review['reference']==source()['url']
        assert 'não foi demonstrada' in review['evidence']
        assert not review['facts_verified'] and not e['facts_verified']
    assert reopened.public_sources('redes experimentais')
    assert not reopened.public_sources(job['query'])
    assert investigate(i,job,[source()])['status']=='ALREADY_REVIEWED'


def test_no_match_does_not_refute_and_originals_preserved(tmp_path):
    p,i,job=fixture(tmp_path);before=originals(i)
    rows=[source('Raízes crescem. Redes podem distribuir informação.'),
          source(rev=101),source(title='Árvore')]
    assert investigate(i,job,rows)['status']=='NO_MATCH_IN_RETURNED_EXCERPTS'
    assert originals(i)==before
    edges=[e for e in i.graph(PUBLIC_SCOPE)['edges'] if e.get('status')=='COMPOSITION_QUESTION']
    assert all(e['investigation']=={'status':'NO_MATCH_IN_RETURNED_EXCERPTS','facts_verified':False} for e in edges)
    with closing(i._connect()) as con,con:
        con.execute("DELETE FROM "+TABLE+" WHERE scope=? AND key=?",(PUBLIC_SCOPE,job['key']))
        assert con.execute("SELECT count(*) FROM "+REVIEW_TABLE).fetchone()[0]==0
    assert originals(i)==before


def test_worker_investigation_uses_existing_budget_and_pause(tmp_path):
    p,i,job=fixture(tmp_path)
    calls=[]
    def lookup(term,timeout):
        calls.append((term,timeout));return [source()]
    w=Maintenance(host(),p,lambda:{},resource=lambda:True,lookup=lookup,clock=lambda:1000)
    assert w._investigation_cycle() is False
    w._research=True
    assert w._investigation_cycle() is True
    assert calls==[(job['query'],5)]
    assert w._investigation_cycle() is False
    c=w.status()['counts']
    assert c['searches']==1 and c['reviews']==1 and c['review_mentions']==1
    w.pause()
    assert w.status()['running'] is False


def test_network_failure_retry_and_pause_discard(tmp_path):
    p,i,job=fixture(tmp_path);before=originals(i)
    now=[1000]
    def failed(*a,**kw):raise OSError('offline')
    w=Maintenance(host(),p,lambda:{},resource=lambda:True,lookup=failed,clock=lambda:now[0])
    w._research=True
    assert w._investigation_cycle() is True
    assert w.status()['counts']['network_errors']==1
    assert nominate(ConceptualIndex(p,read_only=True))[0]
    # Cursor can wrap on the next sweep; no permanent negative receipt.
    now[0]+=121
    w._review_cursor=''
    def stopped(*a,**kw):
        w.pause()
        return [source()]
    w.lookup=stopped
    with pytest.raises(Deferred,match='PAUSED'):w._investigation_cycle()
    assert originals(i)==before
    assert w.status()['counts']['reviews']==0
