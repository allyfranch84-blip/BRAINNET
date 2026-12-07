"""Independent hand-labelled clauses; compare previous real extractor in CI.
Sources are controlled examples, not claims about Wikipedia articles.
"""
import importlib.util
import os
import sys
import json
from pathlib import Path
from moac_semantic import source_candidates,public_value_kind
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from memory_maintenance import step,admit_seed
from test_memory_maintenance import originals

CASES=[
 ("Firewall","Firewall é um sistema de segurança. Firewall é composto por um filtro e um registro. Firewall tem a função de controlar acesso.",
  {("is_a","sistema de segurança"),("has_part","filtro"),("has_part","registro"),("has_function","controlar acesso")}),
 ("Neurônio","Neurônio é uma célula que transmite sinais. Neurônio possui dendritos. Neurônio serve para transmitir sinais.",
  {("is_a","célula"),("has_part","dendritos"),("has_function","transmitir sinais")}),
 ("Programa","Programa é interpretado. Programa é geralmente executado por um intérprete. Programa pode conter erros.",set()),
 ("Bomba","Bomba não possui válvula. Bomba possui válvula quando ligada. Bomba é um equipamento.",{("is_a","equipamento")}),
 ("Turbina","Turbina é formada por rotor. Turbina tem como função converter energia. Ela possui eixo.",{("has_part","rotor"),("has_function","converter energia")}),
 ("Planta","Planta possui raiz, caule e folhas.",{("has_part","raiz"),("has_part","caule"),("has_part","folhas")}),
 ("Rede","Rede é um tipo de sistema.",{("is_a","sistema")}),
 ("Mercúrio (planeta)","Mercúrio é um planeta.",{("is_a","planeta")}),
 ("Mercúrio (elemento)","Mercúrio é um elemento químico.",{("is_a","elemento químico")}),
 ("Módulo","Módulo é um dispositivo. Outro possui cabo. Módulo possui cabo (exceto na versão sem fio). Módulo possui uma entrada e uma saída.",
  {("is_a","dispositivo"),("has_part","entrada"),("has_part","saída")}),
 ("Célula","Célula possui células musculares e glandulares. Célula possui de. Célula possui membrana quando",set()),
]

def article(title,body,n):
    return dict(title=title,extract=body,url='https://pt.wikipedia.org/?oldid='+str(n))

def pairs(rows):
    return {(c.relation.predicate,c.relation.object) for c in rows}

def test_oracle_and_literal_evidence():
    for n,(title,body,expected) in enumerate(CASES,100):
        rows,report=source_candidates([article(title,body,n)],PUBLIC_SCOPE)
        assert pairs(rows)==expected,(title,pairs(rows),expected)
        assert all(c.source_span in body and c.source_title==title for c in rows)
        assert report['admitted_relations']==len(rows)
        assert all(not c.relation.negative for c in rows)

def test_previous_real_baseline():
    path=os.environ.get('BRAINNET_EXTRACTION_BASELINE')
    if not path:return
    spec=importlib.util.spec_from_file_location('semantic_previous_r8',path)
    module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    scores={}
    for name,extract in [('previous',module.source_candidates),('new',source_candidates)]:
        tp=fp=fn=0
        for n,(title,body,expected) in enumerate(CASES,100):
            actual=pairs(extract([article(title,body,n)],PUBLIC_SCOPE)[0])
            tp+=len(actual&expected);fp+=len(actual-expected);fn+=len(expected-actual)
        scores[name]=dict(tp=tp,fp=fp,fn=fn)
    print('R8_EXTRACTION '+json.dumps(scores,sort_keys=True))
    assert scores['new']['tp']>scores['previous']['tp']
    assert scores['new']['fp']<scores['previous']['fp']

def test_legacy_descriptions_not_categories_and_shared_category(tmp_path):
    i=ConceptualIndex(tmp_path/'hmem.db')
    for n,title in enumerate(('Alfa','Beta'),1):
        s=article(title,title+' é um instrumento de medição que registra dados.',n)
        rows,_=source_candidates([s],PUBLIC_SCOPE)
        assert i.ingest_public(PUBLIC_SCOPE,s,rows,origin_scope='fixture')['added']==1
    body='Gama é uma área interdisciplinar que combina muitos conhecimentos.'
    i.ingest(PUBLIC_SCOPE,kind='public',reference='https://pt.wikipedia.org/?oldid=3',label='Gama',
        text=body,origin_scope='fixture',lookup_keys=['gama'],proposals=[dict(kind='relation',
         roles=dict(subject='gama',predicate='is_a',object='área interdisciplinar que combina muitos conhecimentos'),
         gloss='',start=0,end=len(body))])
    before=originals(i)
    graph=i.graph(PUBLIC_SCOPE)
    group=[n for n in graph['nodes'] if n['status']=='CATEGORY_CANDIDATE']
    assert len(group)==1 and group[0]['label']=='instrumento de medição' and group[0]['support_count']==2
    assert not group[0]['facts_verified']
    assert len([e for e in graph['edges'] if e.get('origin')=='PUBLIC_CATEGORY_SHARED'])==2
    gamma=next(n for n in graph['nodes'] if n['label']=='gama')
    assert not gamma.get('category_candidates') and gamma['definition']
    assert step(i,cap=12)['eligible']==2
    assert originals(i)==before

def test_qualified_titles_remain_separate_and_empty_archive(tmp_path):
    i=ConceptualIndex(tmp_path/'hmem.db')
    for n,(title,body,_) in enumerate(CASES[7:9],20):
        s=article(title,body,n)
        assert admit_seed(i,title.lower(),s,check=lambda:None)['added']==0 # explicit seed rejects parentheses
        rows,_=source_candidates([s],PUBLIC_SCOPE)
        assert len(rows)==1 and rows[0].relation.subject==title.lower()
        i.ingest_public(PUBLIC_SCOPE,s,rows,origin_scope='fixture')
    assert not i.public_sources('mercúrio')
    assert i.public_sources('mercúrio (planeta)') and i.public_sources('mercúrio (elemento)')
    s=article('Programa','Programa é interpretado.',30)
    assert admit_seed(i,'programa',s,check=lambda:None)['added']==0
    assert i.public_sources('programa')
    assert public_value_kind('is_a','interpretado')=='description'
    assert public_value_kind('has_part','membrana celular')=='component'
    assert public_value_kind('has_function','transmitir sinais')=='function'
