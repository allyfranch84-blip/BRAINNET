"""Exploration across unlike sources; persisted question nodes, not facts."""
from contextlib import closing
from memory_maintenance import step,admit_seed,TABLE
from memory_maintenance_worker import Maintenance
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from test_memory_maintenance import originals,host


def ingest(i,title,rev,relations,claims=()):
    text='Fonte controlada: '+title+' apresenta as propriedades descritas nesta amostra.'
    units=[dict(kind='relation',roles=dict(subject=title.lower(),predicate=p,object=o),
                gloss='',start=0,end=len(text)) for p,o in relations]
    units.extend(dict(kind='state',roles=dict(entity=title.lower(),state='public_study_proposal',
                      facet=p,value=o),gloss='Proposição candidata controlada.',start=0,end=len(text)) for p,o in claims)
    i.ingest(PUBLIC_SCOPE,kind='public',reference='https://pt.wikipedia.org/?oldid='+str(rev),
             label=title,text=text,proposals=units,origin_scope='fixture',lookup_keys=[title.lower()])


def test_transfer_persists_as_question_with_two_sources(tmp_path):
    p=tmp_path/'hmem.db';i=ConceptualIndex(p)
    ingest(i,'Árvore',101,[('has_part','raízes'),('is_a','planta')],[('domain','biologia')])
    ingest(i,'Rede',102,[('has_function','distribuir informação')],[('domain','computação')])
    before=originals(i)
    total=0;cursor=prune=explore=''
    for _ in range(8):
        r=step(i,cursor,prune,cap=12,exploration_cursor=explore)
        cursor,prune,explore=r['cursor'],r['prune_cursor'],r['exploration_cursor']
        total+=r['experiments']
    assert total==1
    graph=ConceptualIndex(p,read_only=True).graph(PUBLIC_SCOPE)
    hubs=[n for n in graph['nodes'] if n['kind']=='composition_candidate']
    assert len(hubs)==1 and hubs[0]['status']=='COMPOSITION_QUESTION'
    assert not hubs[0]['facts_verified']
    assert 'raízes' in hubs[0]['label'] and 'distribuir informação' in hubs[0]['label']
    links=[e for e in graph['edges'] if e.get('status')=='COMPOSITION_QUESTION']
    assert len(links)==2 and all(e['reference']!=e['target_reference'] for e in links)
    assert all(e['test'] and not e['facts_verified'] for e in links)
    tree=next(n for n in graph['nodes'] if n['label']=='árvore')
    assert tree['category_candidates']==['planta'] and tree['domains']==['biologia']
    assert originals(i)==before
    # Invalidate a derived row, then revalidate and prune on the next sweep.
    with closing(i._connect()) as con,con:
        con.execute("UPDATE "+TABLE+" SET key='invalid' WHERE key=(SELECT min(key) FROM "+TABLE+")")
    assert step(i,cap=12)['pruned']==1
    assert originals(i)==before


def test_facets_and_category_frontier_and_seed(tmp_path):
    p=tmp_path/'empty.db';i=ConceptualIndex(p)
    source=dict(title='Planta',extract='Planta é um organismo.',url='https://pt.wikipedia.org/?oldid=200')
    r=admit_seed(i,'planta',source,check=lambda:None)
    assert r['added']>0
    assert i.public_sources('planta')
    out=step(i,cap=12)
    assert out['categories']>0 and out['eligible']>0
    assert out['topic']=='organismo'
    assert admit_seed(i,'outro',source,check=lambda:None)['added']==0


def test_worker_explicit_seed_without_existing_db(tmp_path):
    path=tmp_path/'hmem.db';calls=[]
    def lookup(term,timeout):
        calls.append(term)
        return [dict(title='Planta',extract='Planta é um organismo.',url='https://pt.wikipedia.org/?oldid=201')]
    w=Maintenance(host(),path,lambda:{},resource=lambda:True,lookup=lookup)
    w._seed='planta';w._research=True
    w.cycle()
    assert calls==['planta'] and w.status()['counts']['learned']>0
    assert path.is_file()
    assert w._seed is None
