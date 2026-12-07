"""D1/D2/W7e real SQLite paths, actual extracted bridge branch, no live LLM."""
import ast
import hashlib
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace
from statistics import median
import pytest
from concept_association import evaluate,associate
from concept_activity import selected_units
from moac_conceptual_memory import ConceptualIndex,PUBLIC_SCOPE
from wave_hypothesis_consumer import review
from test_memory_restructure import store,SCOPE
from test_concept_association import public_study

def fixture(tmp_path,extra=False):
    p=tmp_path/'hmem.db';idx=ConceptualIndex(p)
    pairs=[('lapis','has_part','grafite'),('lapis','has_function','escrita'),
           ('pincel','has_part','cerdas'),('pincel','has_function','pintura')]
    if extra:pairs.append(('pincel','has_part','cabo'))
    for i,(s,pred,o) in enumerate(pairs):store(idx,i,s,pred,o)
    store(idx,100,'pincel','has_function','private-other',scope='other')
    return idx,ConceptualIndex(p,read_only=True)

def working(idx):
    return evaluate(idx,SCOPE,'lapis','pincel',lambda:None)

def run(idx,state,**kw):
    opts=dict(live=lambda:True,check=lambda:None,clock=lambda:0.)
    opts.update(kw)
    return review(idx,state,SCOPE,**opts)

def test_real_four_premises_no_write_and_no_direct_connection(tmp_path):
    idx,reader=fixture(tmp_path);before=hashlib.sha256(Path(idx.db_path).read_bytes()).digest()
    state=working(reader)
    assert state['status']=='NO_CONNECTION' and associate(reader,SCOPE,'lapis','pincel',lambda:None) is None
    receipt=run(reader,state)
    assert receipt['status']=='REVIEW_READY' and receipt['literal_revalidated']==4
    assert 'não uma relação comprovada' in receipt['reply'] and 'grafite' in receipt['reply'] and 'cerdas' in receipt['reply']
    assert 'private-other' not in str(receipt)
    assert not receipt['facts_verified'] and not receipt['next_check_executed'] and not receipt['action_authorized']
    assert len(selected_units(dict(status='CONVERSATION',chat_vehicle={'path':'WAVES_ROLE_ANALOGY'},wave_review=receipt),SCOPE))==4
    assert hashlib.sha256(Path(idx.db_path).read_bytes()).digest()==before

def test_scope_cancel_stale_and_opposition(tmp_path,monkeypatch):
    idx,reader=fixture(tmp_path);state=working(reader)
    assert run(reader,state,live=lambda:False)['status']=='SCOPE_REJECTED'
    class Cancelled(RuntimeError):pass
    def cancel():raise Cancelled()
    with pytest.raises(Cancelled):run(reader,state,check=cancel)
    with monkeypatch.context() as m:
        m.setattr(ConceptualIndex,'evidence',lambda *a:'changed span')
        assert run(reader,state)['status']=='STALE_EVIDENCE'
    store(idx,200,'lapis','has_part','grafite',polarity='negative')
    assert run(reader,working(reader))['status']=='BLOCKED_EVIDENCE'

def test_strict_public_source_overflow_never_becomes_missing(tmp_path):
    idx=ConceptualIndex(tmp_path/'hmem.db')
    for n in range(5):
        idx.ingest(PUBLIC_SCOPE,kind='public',reference='https://pt.wikipedia.org/?oldid='+str(1000+n),
                   label='Nera',text='Nera é uma linguagem experimental.',proposals=[],
                   origin_scope='fixture',lookup_keys=['nera'])
    reader=ConceptualIndex(idx.db_path,read_only=True)
    assert reader.public_sources('nera')==()
    with pytest.raises(ValueError,match='PUBLIC_SOURCE_WINDOW_LIMIT'):reader.public_sources('nera',strict=True)
    state=evaluate(reader,'chat-a','Nera','Zota',lambda:None)
    assert state['status']=='BLOCKED_EVIDENCE' and state['profiles'][0]['status']=='AMBIGUOUS_SOURCE'

def test_public_legacy_descriptive_values_not_reused_as_roles(tmp_path):
    idx=ConceptualIndex(tmp_path/'hmem.db')
    for n,(title,part,cat) in enumerate([('Alfa','rotor','dispositivo que realiza várias operações'),('Beta','eixo','instrumento')]):
        body=title+' é '+cat+'. '+title+' possui '+part+'.'
        clauses=body.split('. ')
        idx.ingest(PUBLIC_SCOPE,kind='public',reference='https://pt.wikipedia.org/?oldid='+str(300+n),label=title,
                   text=body,origin_scope='fixture',lookup_keys=[title.lower()],
                   proposals=[dict(kind='relation',roles=dict(subject=title.lower(),predicate='is_a',object=cat),
                       gloss='',start=0,end=len(clauses[0])+1),
                       dict(kind='relation',roles=dict(subject=title.lower(),predicate='has_part',object=part),
                       gloss='',start=len(clauses[0])+2,end=len(body))])
    reader=ConceptualIndex(idx.db_path,read_only=True)
    state=evaluate(reader,SCOPE,'alfa','beta',lambda:None)
    assert state['status']=='NO_CONNECTION'
    assert run(reader,state)['status']=='BLOCKED_EVIDENCE'

def bridge(budget):
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_vehicle_chat')
    branch=next(n for n in ast.walk(method) if isinstance(n,ast.If) and ast.unparse(n.test)=='pair'
                and any(isinstance(x,ast.ImportFrom) and x.module=='concept_association' for x in n.body))
    module=ast.parse('def run(self,question,scope,pair,index,budget,mode,started):\n    pass')
    module.body[0].body=branch.body
    env=dict(os=os,time=time,current_task_budget=SimpleNamespace(get=lambda:budget),
             archive=SimpleNamespace(concept_scope_available=lambda s:bool(s)),
             _load_app_config=lambda:{'research_auto':True})
    exec(compile(ast.fix_missing_locations(module),'actual_bridge_branch','exec'),env)
    return env['run']

def test_real_bridge_structural_route_and_direct_precedence(tmp_path,monkeypatch):
    idx,reader=fixture(tmp_path);events=[]
    monkeypatch.delenv('BRAINNET_MCOA_GAP_RESEARCH',raising=False)
    monkeypatch.delenv('BRAINNET_WAVES_ROLE_REVIEW',raising=False)
    monkeypatch.delenv('BRAINNET_WAVES_ROLE_SHADOW',raising=False)
    budget=SimpleNamespace(task_id='fixture',check_active=lambda:None)
    def forbidden(*a,**k):raise AssertionError('unapproved research/write')
    h=SimpleNamespace(_active_workspace_chat=SCOPE,_kernel=SimpleNamespace(),
        _push_event=lambda *a:events.append(a),_readonly_research=forbidden,_moac_durable_public=forbidden)
    method=bridge(budget)
    def call():return method(h,'Qual a relação entre lapis e pincel?',SCOPE,('lapis','pincel'),reader,budget,'auto',time.perf_counter())
    r=call()
    assert r['chat_vehicle']['path']=='WAVES_ROLE_ANALOGY'
    assert r['semantic_learning_blocked'] and not r['goal_verified'] and not r['dispatched']
    assert len(selected_units(r,SCOPE))==4
    assert any(e[1]['kind']=='wave_role_review' for e in events)
    store(idx,201,'lapis','has_part','cerdas')
    r=call()
    assert r['chat_vehicle']['path']=='CONCEPT_INTEGRATED_ASSOCIATION'
    assert 'wave_review' not in r

def test_real_bridge_d2_admission_then_retrieval(tmp_path,monkeypatch):
    idx=ConceptualIndex(tmp_path/'hmem.db');public_study(idx)
    reader=ConceptualIndex(idx.db_path,read_only=True);calls=[]
    monkeypatch.setenv('BRAINNET_MCOA_GAP_RESEARCH','1')
    budget=SimpleNamespace(task_id='fixture',check_active=lambda:None)
    source=dict(title='Zota',extract='Zota é uma ferramenta. Zota contém programação.',url='https://pt.wikipedia.org/?oldid=124')
    def lookup(question,automatic):
        calls.append(question);return dict(status='SOURCES_FOUND',sources=[source])
    def store_public(action,scope,src,candidates):
        assert action=='store'
        return idx.ingest_public(PUBLIC_SCOPE,src,candidates,origin_scope=scope)['added']
    h=SimpleNamespace(_active_workspace_chat='chat-a',_kernel=SimpleNamespace(),
        _push_event=lambda *a:None,_readonly_research=lookup,_moac_durable_public=store_public)
    r=bridge(budget)(h,'Qual a relação entre Nera e Zota?','chat-a',('nera','zota'),reader,budget,'auto',time.perf_counter())
    assert r['chat_vehicle']['path']=='MCOA_GAP_RESEARCH'
    assert r['status']=='CONVERSATION' and calls==['O que é zota?']
    assert r['gap_research']['reevaluated'] and reader.public_sources('zota')
    assert selected_units(r,'chat-a')

def test_paired_exact_and_fhrr_shadow_with_actual_consumer(tmp_path):
    from hyperdimensional import FHRRHyperdimensionalEngine
    from wave_auxiliary_budget import WaveAuxiliaryBudget
    idx,reader=fixture(tmp_path,extra=True)
    engine=FHRRHyperdimensionalEngine(dimension=10000)
    gate=WaveAuxiliaryBudget(task_reader=lambda:None,clock=lambda:0.)
    exact=run(reader,working(reader))
    shadow=run(reader,working(reader),engine=engine,auxiliary=gate.session())
    assert shadow['comparison']=='SHADOW_COMPARED'
    assert exact['reply']==shadow['reply'] and exact['premises']==shadow['premises']
    assert shadow['candidate_count']==2
    # Actual measured CPU pipeline (D1 reads + W7e + revalidation).
    # Report any timeout honestly, never treat this as full chat/hardware cost.
    times={'exact':[],'shadow':[]};statuses={'exact':{},'shadow':{}};compared=0
    real_gate=WaveAuxiliaryBudget(task_reader=lambda:None)
    for i in range(12):
        for mode in (('exact','shadow') if i%2==0 else ('shadow','exact')):
            t=time.perf_counter();state=working(reader)
            opts=dict(engine=engine,auxiliary=real_gate.session()) if mode=='shadow' else {}
            row=review(reader,state,SCOPE,live=lambda:True,check=lambda:None,**opts)
            times[mode].append((time.perf_counter()-t)*1000)
            statuses[mode][row['status']]=statuses[mode].get(row['status'],0)+1
            if row['comparison']=='SHADOW_COMPARED' if row['status']=='REVIEW_READY' else False:compared+=1
    print('W7E_PAIRED '+json.dumps(dict(repetitions=12,dimensions=10000,statuses=statuses,
          shadow_compared=compared,timing_ms={k:dict(p50=median(v),p95=max(v)) for k,v in times.items()},
          same_production_reply=True,model_calls=0,full_chat_measured=False),sort_keys=True))
