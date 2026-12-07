"""Bounded transport and real worker/HMEM with controlled public sources."""
from email.message import Message
from types import SimpleNamespace
import pytest
from public_link_research import public_reference,public_ip,fetch_public_link,extract_html
from memory_maintenance_worker import Maintenance,Deferred
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from test_memory_maintenance import host

URL='https://www.example.org/study'
HTML='<html><head><title>Estudo</title></head><body><nav>Ignore</nav><main><h1>Neurônio</h1><p>Neurônio é uma célula.</p><script>Neurônio possui mentira.</script><p>Neurônio possui dendritos.</p></main></body></html>'

def test_link_reader_pinned_and_bounded():
    seen=[]
    class Conn:
        def __init__(self,host,ip,timeout):seen.append((host,ip,timeout))
        def request(self,method,path,headers):
            assert method=='GET' and path=='/study' and 'Cookie' not in headers
        def getresponse(self):
            h=Message();h['Content-Type']='text/html; charset=utf-8'
            return SimpleNamespace(status=200,headers=h,read=lambda n:HTML.encode())
        def close(self):seen.append('closed')
    row=fetch_public_link(URL,resolver=lambda host:'8.8.8.8',connection=Conn)
    assert row['title']=='Neurônio' and row['extract']=='Neurônio é uma célula. Neurônio possui dendritos.'
    assert seen[0][:2]==('www.example.org','8.8.8.8') and seen[-1]=='closed'
    with pytest.raises(ValueError,match='NON_PUBLIC_HOST'):
        fetch_public_link(URL,resolver=lambda host:'127.0.0.1',connection=Conn)
    assert extract_html('<h1>Teste</h1><p>'+'a'*3000+'</p>',URL)['truncated']

def test_reject_private_addresses_and_sensitive_links():
    for url in ['http://example.org','https://127.0.0.1/','https://localhost/','https://x.local/',
                'https://user:password@example.org/','https://example.org/?token=x',
                'https://example.org:8443/','file:///etc/passwd','https://example.org/#section']:
        assert not public_reference(url),url
    for ip in ['127.0.0.1','10.0.0.1','169.254.169.254','192.168.1.1','100.64.0.1','224.0.0.1','::1']:
        assert not public_ip(ip)
    assert public_reference('https://pt.wikipedia.org/?oldid=12')

def test_queue_real_worker_persisted_incorporation(tmp_path,monkeypatch):
    p=tmp_path/'hmem.db';now=[1000];calls=[]
    def link(url,timeout,**kwargs):
        calls.append(url);return extract_html(HTML,url)
    monkeypatch.setattr('public_link_research.fetch_public_link',link)
    def lookup(term,timeout):
        calls.append(term);return [dict(title='Planta',extract='Planta é um organismo.',url='https://pt.wikipedia.org/?oldid=12')]
    w=Maintenance(host(),p,lambda:{},resource=lambda:True,clock=lambda:now[0],lookup=lookup)
    assert w.enqueue([URL,'Planta',URL])['ok']
    assert len(w.status()['queue'])==2
    assert not w._queue_cycle() and not calls
    w._research=True
    assert w._queue_cycle()
    assert calls==[URL] and not w._queue_cycle()
    now[0]+=121
    assert w._queue_cycle() and calls==[URL,'planta']
    assert all(j['status']=='INCORPORATED' for j in w.status()['queue'])
    i=ConceptualIndex(p,read_only=True)
    assert i.public_sources('neurônio')[0]['url']==URL
    assert i.public_sources('planta')
    graph=i.graph(PUBLIC_SCOPE)
    assert any(e['reference']==URL for e in graph['edges'])
    assert w.status()['counts']['learned']==3

def test_pause_during_fetch_keeps_pending(tmp_path,monkeypatch):
    p=tmp_path/'hmem.db'
    w=Maintenance(host(),p,lambda:{},resource=lambda:True)
    w._research=True;w.enqueue([URL])
    def link(*a,**k):
        w.pause();return extract_html(HTML,URL)
    monkeypatch.setattr('public_link_research.fetch_public_link',link)
    with pytest.raises(Deferred,match='PAUSED'):w._queue_cycle()
    assert w.status()['queue'][0]['status']=='PENDING'
    assert not ConceptualIndex(p,read_only=True).public_sources('neurônio')
    assert not w.clear_pending()['queue']

def test_retry_is_bounded_and_does_not_block_next_item(tmp_path,monkeypatch):
    p=tmp_path/'hmem.db';now=[1000]
    def fail(*a,**k):raise OSError('offline')
    monkeypatch.setattr('public_link_research.fetch_public_link',fail)
    w=Maintenance(host(),p,lambda:{},resource=lambda:True,clock=lambda:now[0],
        lookup=lambda *a,**k:[dict(title='Planta',extract='Planta é um organismo.',url='https://pt.wikipedia.org/?oldid=12')])
    assert not w.enqueue(['Planta','http://bad.org'])['ok']
    assert not w.status()['queue']
    w.enqueue([URL,'Planta']);w._research=True
    for _ in range(4):
        assert w._queue_cycle();now[0]+=121
    rows=w.status()['queue']
    assert next(j for j in rows if j['kind']=='link')['status']=='NETWORK_ERROR'
    assert next(j for j in rows if j['kind']=='topic')['status']=='INCORPORATED'
