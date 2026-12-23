"""Real disposable H-MEM; controlled network and resource fixtures."""
import threading
from pathlib import Path
from types import SimpleNamespace
import pytest
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from moac_semantic import source_candidates
from memory_maintenance import step,projected_edges,admit_research,TABLE
from memory_maintenance_worker import Maintenance,Deferred
from contextlib import closing

def seed(path):
    i=ConceptualIndex(path)
    for title,rev in [('Lápis',1),('Pincel',2)]:
        body=title+' possui partes: madeira e ponta.'
        source=dict(title=title,extract=body,url='https://pt.wikipedia.org/?oldid='+str(rev))
        units=[dict(kind='relation',roles=dict(subject=title.lower(),predicate='has_part',object=o),
                    gloss='',start=0,end=len(body)) for o in ('madeira','ponta')]
        i.ingest(PUBLIC_SCOPE,kind='public',reference=source['url'],label=title,text=body,
                 proposals=units,origin_scope='fixture',lookup_keys=[title.lower()])
    i.ingest('private',kind='document',reference='ac01:private',label='private',text='segredo',
             proposals=[dict(kind='relation',roles=dict(subject='segredo',predicate='has_part',object='madeira'),
                 gloss='',start=0,end=7)])
    return i

def originals(index):
    with closing(index._connect()) as con:
        return tuple(con.execute('SELECT * FROM '+t+' ORDER BY scope, rowid').fetchall()
                     for t in ('hmem_concept_sources','hmem_concept_units','hmem_concept_roles','hmem_concept_provenance'))

def test_persistence_dedup_and_pruning(tmp_path):
    path=tmp_path/'hmem.db';i=seed(path);before=originals(i)
    a=step(i,cap=12)
    assert a['added']==2 and a['stored']==2 and a['complete']
    assert a['topic'] in ('madeira','ponta')
    i=ConceptualIndex(path)
    graph=i.graph(PUBLIC_SCOPE)
    links=[e for e in graph['edges'] if e.get('origin')=='PUBLIC_MAINTENANCE']
    assert len(links)==2 and all(not e['facts_verified'] for e in links)
    assert all('segredo' not in str(e) for e in links)
    b=step(i,cap=12)
    assert b['added']==0 and b['duplicates']>0 and b['stored']==2
    assert originals(i)==before
    # Damage only the derived reference, never the original.
    with closing(i._connect()) as con,con:
        con.execute("UPDATE "+TABLE+" SET key='invalid' WHERE key=(SELECT min(key) FROM "+TABLE+")")
    c=step(i,cap=12)
    assert c['pruned']==1 and c['added']==1 and c['stored']==2
    assert originals(i)==before

def test_cursor_and_rollback(tmp_path):
    i=seed(tmp_path/'hmem.db');before=originals(i)
    n=[0]
    def cancel():
        n[0]+=1
        if n[0]>=4:raise Deferred('PAUSED')
    with pytest.raises(Deferred):step(i,cap=4,check=cancel)
    a=step(i,cap=1);b=step(i,a['cursor'],a['prune_cursor'],cap=1)
    assert a['scanned']==b['scanned']==1 and a['cursor']!=b['cursor']
    assert originals(i)==before

def test_research_requires_public_origin_and_exact_source(tmp_path):
    i=seed(tmp_path/'hmem.db');a=step(i,cap=12)
    t=a['topic'];source=dict(title=t.capitalize(),extract=t.capitalize()+' é um material natural.',
                                  url='https://pt.wikipedia.org/?oldid=55')
    assert admit_research(i,t,'invalid',source,check=lambda:None)==0
    assert admit_research(i,t,a['topic_unit'],dict(source,title='Outro'),check=lambda:None)==0
    n=admit_research(i,t,a['topic_unit'],source,check=lambda:None)
    assert n>0
    assert admit_research(i,t,a['topic_unit'],source,check=lambda:None)==0
    assert ConceptualIndex(i.db_path,read_only=True).public_sources(t)

def host():
    return SimpleNamespace(is_running=True,_runtime_task_lock=threading.RLock(),_runtime_tasks={})

def test_worker_active_pressure_and_pause_before_admission(tmp_path):
    path=tmp_path/'hmem.db';i=seed(path);k=host()
    w=Maintenance(k,path,lambda:{},resource=lambda:False)
    with pytest.raises(Deferred,match='RESOURCE_PRESSURE'):w.cycle()
    w.resource=lambda:True;k._runtime_tasks['task']=object()
    with pytest.raises(Deferred,match='ACTIVE_TASK'):w.cycle()
    k._runtime_tasks.clear();w._research=True
    before=originals(i)
    def lookup(term,timeout):
        assert term in ('madeira','ponta')
        w.pause()
        return [dict(title=term.capitalize(),extract=term.capitalize()+' é um material natural.',
                     url='https://pt.wikipedia.org/?oldid=77')]
    w.lookup=lookup
    with pytest.raises(Deferred,match='PAUSED'):w.cycle()
    assert originals(i)==before
    assert w.status()['counts']['searches']==1
    assert w.status()['counts']['learned']==0

def test_worker_real_thread_start_pause(tmp_path):
    path=tmp_path/'hmem.db';seed(path)
    w=Maintenance(host(),path,lambda:{},resource=lambda:True)
    assert w.start('reduced',False)['running']
    thread=w._thread
    assert w.start('normal',True)['running'] and w._thread is thread
    w.pause();thread.join(2)
    assert not thread.is_alive() and not w.status()['running']
    assert w.status()['status']=='PAUSED'


def test_worker_online_starts_from_public_evidence_and_projects_target(tmp_path):
    p=tmp_path/'hmem.db';i=seed(p);queries=[]
    def lookup(term,timeout):
        queries.append(term)
        return [dict(title=term.capitalize(),extract=term.capitalize()+' é um material natural.',
                     url='https://pt.wikipedia.org/?oldid=123')]
    w=Maintenance(host(),p,lambda:{},lookup=lookup,resource=lambda:True)
    w._research=True;w._level='normal';w.cycle()
    assert len(queries)==1 and queries[0] in ('madeira','ponta')
    assert w.status()['counts']['added']>0
    assert w.status()['counts']['learned']>0
    graph=i.graph(PUBLIC_SCOPE)
    assert any(e.get('origin')=='PUBLIC_MAINTENANCE' for e in graph['edges'])
    assert any(e.get('origin')=='PUBLIC_RELATION_LEXICAL_TARGET' for e in graph['edges'])
    assert not graph['facts_verified']
    assert 'segredo' not in str(queries)


def test_online_empty_or_private_only_requires_public_seed(tmp_path):
    p=tmp_path/'hmem.db';queries=[]
    def lookup(term,timeout):
        queries.append(term)
        return [dict(title=term.capitalize(),extract=term.capitalize()+' é um material natural.',
                     url='https://pt.wikipedia.org/?oldid=456')]
    w=Maintenance(host(),p,lambda:{},lookup=lookup,resource=lambda:True)
    w._research=True;w.cycle()
    assert w.status()['status']=='PUBLIC_SEED_REQUIRED' and not queries
    i=ConceptualIndex(p)
    i.ingest('private',kind='document',reference='ac01:secret',label='segredo',text='segredo',
             proposals=[dict(kind='relation',roles=dict(subject='segredo',predicate='has_part',object='madeira'),gloss='',start=0,end=7)])
    w.cycle()
    assert w.status()['status']=='PUBLIC_SEED_REQUIRED' and not queries
    assert w.enqueue(['Madeira'])['ok']
    w.cycle()
    assert queries==['madeira'] and w.status()['counts']['learned']>0
    assert any(n['label'].casefold()=='madeira' for n in i.graph(PUBLIC_SCOPE)['nodes'])


def test_global_auto_research_setting_is_visible_and_enforced(tmp_path):
    w=Maintenance(host(),tmp_path/'hmem.db',lambda:{'research_auto':False},lookup=lambda *a,**k:pytest.fail('network disabled'),resource=lambda:True)
    w._research=True;w.cycle()
    assert w.status()['status']=='RESEARCH_DISABLED'
    assert not w.status()['research_available']


def test_projection_limit_applied_after_visible_sources(tmp_path):
    p=tmp_path/'hmem.db';i=seed(p)
    for title,rev in [('Tijolo',31),('Telha',32)]:
        body=title+' possui parte: argila.'
        i.ingest(PUBLIC_SCOPE,kind='public',reference='https://pt.wikipedia.org/?oldid='+str(rev),
                 label=title,text=body,origin_scope='fixture',lookup_keys=[title.lower()],
                 proposals=[dict(kind='relation',roles=dict(subject=title.lower(),predicate='has_part',object='argila'),
                                 gloss='',start=0,end=len(body))])
    step(i,cap=12)
    with closing(i._connect()) as con:
        pairs=con.execute("SELECT a.source_id,b.source_id FROM "+TABLE+" l "
            "JOIN hmem_concept_units a ON a.scope=l.scope AND a.unit_id=l.left_unit "
            "JOIN hmem_concept_units b ON b.scope=l.scope AND b.unit_id=l.right_unit ORDER BY l.key").fetchall()
    assert len(pairs)>1
    chosen=next(pair for pair in pairs[1:] if set(pair)!=set(pairs[0]))
    visible=[n for n in i.graph(PUBLIC_SCOPE)['nodes'] if n.get('source_id') in chosen]
    assert len(projected_edges(ConceptualIndex(p,read_only=True),visible,limit=1))==1


def test_foreground_interrupt_during_lookup_does_not_consume_topic(tmp_path):
    p=tmp_path/'hmem.db';i=seed(p);k=host();clock=[0.];queries=[]
    def lookup(term,timeout):
        queries.append(term)
        if len(queries)==1:k._runtime_tasks['foreground']=True
        return [dict(title=term.capitalize(),extract=term.capitalize()+' é um material natural.',
                     url='https://pt.wikipedia.org/?oldid=789')]
    w=Maintenance(k,p,lambda:{},lookup=lookup,resource=lambda:True,clock=lambda:clock[0])
    w._research=True;w._level='normal'
    with pytest.raises(Deferred,match='ACTIVE_TASK'):w.cycle()
    assert queries and queries[0] not in w._attempted and not w.status()['counts']['learned']
    k._runtime_tasks.clear();clock[0]=61.;w.cycle()
    assert len(queries)==2 and queries[0]==queries[1]
    assert w.status()['counts']['learned']>0
