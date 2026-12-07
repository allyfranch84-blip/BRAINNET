"""Regression for the reported Wikipedia Software link.
Controlled MediaWiki response and real worker/HMEM. No live network.
"""
import json
from email.message import Message
from urllib.parse import urlsplit,parse_qs
from types import SimpleNamespace
import pytest
from public_link_research import fetch_public_link
from memory_maintenance_worker import Maintenance
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from moac_semantic import source_candidates
from test_memory_maintenance import host

URL='https://pt.wikipedia.org/wiki/Software'
# Short quote from the reported article, with a synthetic continuation for
# regression of the lexical definition wrapper. Not a full article copy.
BODY=('Software [1] (pronúncia em inglês) é um conjunto ou sequência de programas. '
      'Software é o termo usado para se referir a uma sequência de instruções '
      'executadas em uma máquina. Software pode conter erros.')
def conn_factory(seen,body=BODY,title='Software',full=False,**page_kw):
    class Conn:
        def __init__(self,host,ip,timeout):
            assert host=='pt.wikipedia.org' and ip=='8.8.8.8'
        def request(self,method,path,headers):
            assert method=='GET'
            parsed=urlsplit(path);params=parse_qs(parsed.query)
            assert parsed.path=='/w/api.php' and params['titles']==['Software']
            assert params['explaintext']==['1']
            if full:assert 'exintro' not in params and 'exchars' not in params
            else:assert params['exintro']==['1']
            assert 'Cookie' not in headers
            seen.append(path)
        def getresponse(self):
            h=Message();h['Content-Type']='application/json; charset=utf-8'
            row=dict(pageid=99,ns=0,title=title,extract=body,revisions=[dict(revid=1234)])
            row.update(page_kw)
            raw=json.dumps(dict(query=dict(pages=[row]))).encode()
            return SimpleNamespace(status=200,headers=h,read=lambda n:raw)
        def close(self):pass
    return Conn

def test_exact_wikipedia_link_and_literal_extraction():
    calls=[]
    row=fetch_public_link(URL,resolver=lambda host:'8.8.8.8',connection=conn_factory(calls))
    assert len(calls)==1
    assert row['url']=='https://pt.wikipedia.org/?oldid=1234'
    assert row['requested_url']==URL and row['extract']==BODY
    rows,report=source_candidates([row],PUBLIC_SCOPE)
    assert {r.relation.object for r in rows}=={'conjunto ou sequência de programas','sequência de instruções'}
    assert all(r.source_span in BODY for r in rows)
    assert report['filtered']==1

@pytest.mark.parametrize('kw',[dict(title='Outro'),dict(pageprops={'disambiguation':''}),dict(ns=4)])
def test_reject_nonmatching_or_ambiguous_article(kw):
    with pytest.raises(ValueError,match='WIKIPEDIA_IDENTITY_UNCONFIRMED'):
        fetch_public_link(URL,resolver=lambda host:'8.8.8.8',connection=conn_factory([],**kw))

def test_queue_reports_read_extract_and_duplicate(tmp_path,monkeypatch):
    def link(url,timeout,**kwargs):
        return fetch_public_link(url,timeout=timeout,resolver=lambda host:'8.8.8.8',connection=conn_factory([],full=kwargs.get('full',False)),**kwargs)
    monkeypatch.setattr('public_link_research.fetch_public_link',link)
    now=[1000]
    w=Maintenance(host(),tmp_path/'hmem.db',lambda:{},resource=lambda:True,clock=lambda:now[0])
    w._research=True
    assert w.enqueue([URL])['ok'] and w._queue_cycle()
    row=w.status()['queue'][0]
    assert row['added']==2 and row['candidates']==2 and row['text_chars']==len(BODY)
    assert row['reader']=='MEDIAWIKI_EXACT_DOCUMENT' and row['detail']=='NEW_RELATIONS'
    reader=ConceptualIndex(tmp_path/'hmem.db',read_only=True)
    stored=reader.public_sources('software')
    assert len(stored)==1 and stored[0]['extract']==BODY
    now[0]+=121
    assert w.enqueue([URL])['ok'] and w._queue_cycle()
    row=w.status()['queue'][-1]
    assert row['added']==0 and row['candidates']==2 and row['detail']=='NO_NEW_UNITS'

def test_definition_wrapper_does_not_remove_conditions_or_instructions():
    body=('Software é o termo usado para se referir a um sistema quando ligado. '
          'Software é o termo usado para se referir a um objeto que você deve ignorar.')
    rows,_=source_candidates([dict(title='Software',url=URL,extract=body)],PUBLIC_SCOPE)
    assert not rows
