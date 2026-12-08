"""Recall contracts against temporary SQLite databases only."""
import sqlite3
from contextlib import closing
from memory_recall import recall,read_record

def setup_hmem(tmp_path):
    path=tmp_path/'hmem_memory.db'
    with closing(sqlite3.connect(path)) as conn,conn:
        conn.execute('CREATE TABLE hmem_nodes (node_id TEXT PRIMARY KEY, concept_label TEXT, timestamp REAL, payload_json TEXT)')
        conn.execute('CREATE TABLE hmem_schemas (schema_id TEXT PRIMARY KEY, concept_label TEXT, last_updated REAL, sample_count INTEGER, payload_json TEXT)')
        conn.executemany('INSERT INTO hmem_nodes VALUES (?,?,?,?)',[('a','Edição gráfica',1,'{"test":true}'),('b','Música',2,'secret')])
        conn.execute('INSERT INTO hmem_schemas VALUES (?,?,?,?,?)',('s','Edição gráfica',3,4,'x'*5000))
    return path

def test_accent_insensitive_search_preserves_identity_and_omits_payload(tmp_path):
    path=setup_hmem(tmp_path); before=path.read_bytes()
    outcome=recall(tmp_path,'edicao grafica')
    assert outcome['status']=='OBSERVED'
    assert [r['id'] for r in outcome['matches']]==['s','a']
    assert all('payload' not in r and not r['execution_authorized'] for r in outcome['matches'])
    assert path.read_bytes()==before
    assert not (tmp_path/'core1_pdag.db').exists()

def test_exact_record_and_bounded_payload(tmp_path):
    path=setup_hmem(tmp_path); before=path.read_bytes()
    r=read_record(tmp_path,'hmem_schemas','s')
    assert r['status']=='OBSERVED' and r['truncated'] and len(r['payload'])==4000
    assert r['execution_authorized'] is False
    assert read_record(tmp_path,'hmem_nodes',"a' OR 1=1")['status']=='NOT_FOUND'
    assert path.read_bytes()==before

def test_empty_and_unavailable_are_distinct(tmp_path):
    assert recall(tmp_path,'paint')['status']=='UNAVAILABLE'
    setup_hmem(tmp_path)
    r=recall(tmp_path,'paint')
    assert r['status']=='OBSERVED' and not r['matches']


def test_fhrr_recovers_lexically_related_forms_without_claiming_meaning(tmp_path):
    from hyperdimensional import FHRRHyperdimensionalEngine
    path=tmp_path/'core1_pdag.db'
    with closing(sqlite3.connect(path)) as conn,conn:
        conn.execute('CREATE TABLE pdag_nodes (context_key TEXT, intent TEXT, last_active REAL, consecutive_successes INTEGER, pipeline_spec TEXT)')
        conn.executemany('INSERT INTO pdag_nodes VALUES (?,?,?,?,?)',[
            ('route','abra o paint',1,1,'{}'),('other','música',2,1,'{}')])
    before=path.read_bytes()
    engine=FHRRHyperdimensionalEngine(dimension=10000)
    assert not recall(tmp_path,'abrir')['matches']
    outcome=recall(tmp_path,'abrir',engine=engine)
    assert [r['id'] for r in outcome['matches']]==['route']
    assert outcome['matches'][0]['match']=='FHRR_LEXICAL_CANDIDATE'
    assert outcome['matches'][0]['lexical_score']==0
    assert not outcome['matches'][0]['execution_authorized']
    assert len(engine._token_cache)==0 and path.read_bytes()==before

def test_transition_lookup_and_diversity(tmp_path):
    from hyperdimensional import FHRRHyperdimensionalEngine
    path=tmp_path/'core1_pdag.db'
    with closing(sqlite3.connect(path)) as conn,conn:
        conn.execute('CREATE TABLE transitions (id INTEGER PRIMARY KEY, app_name TEXT, intent TEXT, timestamp REAL, steps_json TEXT)')
        conn.executemany('INSERT INTO transitions VALUES (?,?,?,?,?)',
            [(i,'mspaint.exe','abra o paint',float(i),'[]') for i in range(1,9)])
    before=path.read_bytes()
    result=recall(tmp_path,'paint',engine=FHRRHyperdimensionalEngine(dimension=10000))
    assert result['candidate_count']==8
    assert [r['id'] for r in result['matches']]==['8','7','6']
    assert read_record(tmp_path,'transitions','8')['payload']=='[]'
    assert path.read_bytes()==before


def test_cancelled_budget_refuses_reads(tmp_path,monkeypatch):
    import memory_recall as mod
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
    from threading import Event
    import time
    from unittest.mock import Mock
    setup_hmem(tmp_path)
    event=Event();event.set()
    budget=SharedTaskBudget('fixture','BALANCED',time.monotonic()+60,event,ExecutionLimits(1,0,0,0))
    opened=Mock(side_effect=AssertionError('unexpected read'))
    monkeypatch.setattr(mod,'_open',opened)
    r=recall(tmp_path,'edicao',budget=budget)
    assert r['status']=='CANCELLED_OR_EXPIRED' and not r['matches']
    assert read_record(tmp_path,'hmem_nodes','a',budget=budget)['status']=='CANCELLED_OR_EXPIRED'
    opened.assert_not_called()


def test_cancellation_after_sql_discards_data(tmp_path,monkeypatch):
    import memory_recall as mod
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
    from threading import Event
    import time
    setup_hmem(tmp_path)
    for exact in (False,True):
        event=Event()
        budget=SharedTaskBudget('fixture','BALANCED',time.monotonic()+60,event,ExecutionLimits(1,0,0,0))
        original=mod._open
        class Conn:
            def __init__(self,conn):self.conn=conn
            def execute(self,*a,**kw):
                cursor=self.conn.execute(*a,**kw)
                event.set()
                return cursor
            def close(self):self.conn.close()
        with monkeypatch.context() as patch:
            patch.setattr(mod,'_open',lambda *a:Conn(original(*a)))
            r=read_record(tmp_path,'hmem_nodes','a',budget=budget) if exact else recall(tmp_path,'edicao',budget=budget)
        assert r['status']=='CANCELLED_OR_EXPIRED' and not r.get('matches')
        assert 'payload' not in r and not r['execution_authorized']


def test_local_deadline_not_absence(tmp_path):
    setup_hmem(tmp_path)
    r=recall(tmp_path,'edicao',seconds=0)
    assert r['status']=='INCONCLUSIVE' and r['search_truncated'] and not r['matches']
    assert read_record(tmp_path,'hmem_nodes','a',seconds=0)['status']=='INCONCLUSIVE'


def test_kernel_memory_consumer_binds_existing_budget():
    import ast
    from pathlib import Path
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    for name in ('recall','read_record'):
        assert any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name)
                   and n.func.id==name and any(kw.arg=='budget' and ast.unparse(kw.value)=='current_task_budget.get()'
                   for kw in n.keywords) for n in ast.walk(tree))


def test_historical_pdag_receipt_matches_live_proposal_then_penalty(tmp_path):
    import hashlib
    from pdag_engine import MyelinatedPDAGEngine
    from test_pdag_engine import _record_verified_fixture
    path=tmp_path/'core1_pdag.db'
    key='trajectory:rota teste'
    pdag=MyelinatedPDAGEngine(str(path),max_nodes=10,dim=16)
    try:
        _record_verified_fixture(pdag,key,'rota teste')
        def snapshot():
            with closing(sqlite3.connect(path)) as con:return tuple(con.iterdump())
        before=snapshot()
        r=read_record(tmp_path,'pdag_nodes',key)
        proposal=pdag.propose_verified_procedure(key,{'hwnd':1,'pid':2},expected_intent='rota teste')
        source=r['route_provenance']
        assert source['status']=='OBSERVED' and source['stored_is_active']
        assert source['stored_teacher_verified'] and source['stored_is_myelinated']
        assert source['route_version']==proposal['route_version']
        assert source['route_spec_sha256']==proposal['route_spec_sha256']==hashlib.sha256(r['payload'].encode('utf-8')).hexdigest()
        assert not source['live_context_verified'] and not source['execution_authorized']
        assert r['historical_verification']=='UNKNOWN' and snapshot()==before
        assert pdag.apply_user_report_penalty('rota teste')['status']=='PENALTY_APPLIED'
        after=snapshot()
        r=read_record(tmp_path,'pdag_nodes',key)
        source=r['route_provenance']
        assert source['route_version']==proposal['route_version']+1
        assert not source['stored_teacher_verified'] and not source['stored_is_myelinated']
        assert pdag.propose_verified_procedure(key,{'hwnd':1,'pid':2},expected_intent='rota teste') is None
        assert snapshot()==after
    finally:pdag.close()
    # Historical read works without an engine instance and its phase matrix.
    assert read_record(tmp_path,'pdag_nodes',key)['route_provenance']==source


def test_legacy_pdag_history_never_invents_version(tmp_path):
    path=tmp_path/'core1_pdag.db'
    with closing(sqlite3.connect(path)) as conn,conn:
        conn.execute('CREATE TABLE pdag_nodes (context_key TEXT PRIMARY KEY,intent TEXT,last_active REAL,pipeline_spec TEXT)')
        conn.execute("INSERT INTO pdag_nodes VALUES ('legacy','fixture',1,'{}')")
    before=path.read_bytes()
    r=read_record(tmp_path,'pdag_nodes','legacy')
    assert r['status']=='OBSERVED' and r['payload']=='{}'
    assert r['route_provenance']['status']=='UNAVAILABLE'
    assert 'route_version' not in r['route_provenance'] and not r['execution_authorized']
    assert path.read_bytes()==before


def test_truncated_procedural_payload_never_claims_full_digest(tmp_path):
    path=tmp_path/'core1_pdag.db'
    with closing(sqlite3.connect(path)) as conn,conn:
        conn.execute('CREATE TABLE pdag_nodes (context_key TEXT PRIMARY KEY,intent TEXT,last_active REAL,pipeline_spec TEXT,version INTEGER,is_active INTEGER,teacher_verified INTEGER,is_myelinated INTEGER)')
        conn.execute("INSERT INTO pdag_nodes VALUES ('long','fixture',1,?,3,1,1,1)",('x'*5001,))
    before=path.read_bytes()
    r=read_record(tmp_path,'pdag_nodes','long')
    assert r['status']=='OBSERVED' and r['truncated'] and len(r['payload'])==4000
    assert r['route_provenance']['route_version']==3
    assert r['route_provenance']['route_spec_sha256'] is None
    assert not r['route_provenance']['execution_authorized'] and path.read_bytes()==before


def _stored_experience(tmp_path):
    from experience_journal import ExperienceJournal
    plan={'status':'execute','steps':[{'action':'open_app','target':'paint'}]}
    result={'status':'EFFECT_VERIFIED','context_window':{'app':'mspaint.exe'}}
    ident=ExperienceJournal(tmp_path).append('fixture',plan,result)
    assert ident
    return tmp_path/'experience_journal.db',ident


def test_exact_experience_recall_checks_original_receipt(tmp_path):
    from experience_journal import describe_experience
    path,ident=_stored_experience(tmp_path)
    before=path.read_bytes()
    r=read_record(tmp_path,'verified_experiences',ident)
    assert r['status']=='OBSERVED' and r['integrity_status']=='CHECKSUM_MATCH'
    assert r['integrity_checked'] is True and not r['execution_authorized']
    assert describe_experience(tmp_path,ident)['stages']==['Disponibilizar janela']
    assert path.read_bytes()==before


def test_damaged_experience_cannot_become_concept_card(tmp_path):
    from experience_journal import describe_experience
    cases=[('payload_json','{"effect_verified":true,"steps":[{"action":"open_app","target":"other"}]}'),
           ('ghrr_blob',b'x'*4096),('ghrr_blob',b'x'*4097),('ghrr_dim',257),
           ('encoding','unknown'),('checksum','0'*64),('payload_json','x'*5001)]
    for i,(column,value) in enumerate(cases):
        root=tmp_path/str(i)
        root.mkdir()
        path,ident=_stored_experience(root)
        with closing(sqlite3.connect(path)) as conn,conn:
            conn.execute(f'UPDATE verified_experiences SET {column}=? WHERE id=?',(value,ident))
        before=path.read_bytes()
        r=read_record(root,'verified_experiences',ident)
        assert r['status']=='INCONCLUSIVE' and r['reason']=='EXPERIENCE_INTEGRITY_UNCONFIRMED',column
        assert 'payload' not in r and not r['execution_authorized']
        card=describe_experience(root,ident)
        assert card['status']=='INCONCLUSIVE' and 'stages' not in card
        assert not card['execution_authorized'] and path.read_bytes()==before


def test_experience_journal_uses_complete_production_sequence_receipt(tmp_path):
    from copy import deepcopy
    from experience_journal import ExperienceJournal
    from motor_sequence import execute_sequence
    steps=[{'action':'open_app','target':'paint'},
           {'action':'move_to','target':'Ampliar','app':'paint'}]
    plan={'status':'execute','steps':steps}
    receipt=execute_sequence(plan,lambda group,prior:{'status':'EFFECT_VERIFIED','dispatched':True},
                             check_active=lambda:None)
    assert receipt['status']=='EFFECT_VERIFIED'
    journal=ExperienceJournal(tmp_path)
    invalid=[]
    invalid.append({'status':'EFFECT_VERIFIED'})
    for field,value in [('input_only_steps',1),('completed_steps',2.0),('total_steps',True)]:
        invalid.append({**receipt,field:value})
    for field,value in [('postconditions_verified',False),('postconditions_verified',1),
                        ('expected',[]),('start_step',True),('steps',[])]:
        damaged=deepcopy(receipt)
        damaged['sequence_results'][0][field]=value
        invalid.append(damaged)
    invalid.append({**receipt,'sequence_results':[None]})
    for bad in invalid:
        assert journal.append('fixture',plan,bad) is None
    assert not journal.path.exists()
    ident=journal.append('fixture',plan,receipt)
    assert ident
    from experience_journal import describe_experience
    r=read_record(tmp_path,'verified_experiences',ident)
    assert r['integrity_status']=='CHECKSUM_MATCH' and not r['execution_authorized']
    card=describe_experience(tmp_path,ident)
    assert card['stages']==['Disponibilizar janela','Localizar controle e posicionar cursor']
    assert not card['execution_authorized']


def test_experience_abstraction_respects_task_cancellation(tmp_path,monkeypatch):
    import time
    from threading import Event
    from unittest.mock import Mock
    from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
    import memory_recall as memory
    import motor_intent
    from experience_journal import describe_experience
    path,ident=_stored_experience(tmp_path)
    before=path.read_bytes()
    event=Event()
    budget=SharedTaskBudget('fixture','BALANCED',time.monotonic()+60,event,ExecutionLimits(1,0,0,0))
    assert describe_experience(tmp_path,ident,budget=budget)['status']=='OBSERVED'
    original=memory._open
    opened=Mock(wraps=original)
    monkeypatch.setattr(memory,'_open',opened)
    event.set()
    r=describe_experience(tmp_path,ident,budget=budget)
    assert r['status']=='CANCELLED_OR_EXPIRED' and 'stages' not in r
    assert not r['execution_authorized']
    opened.assert_not_called()
    event.clear()
    validate=motor_intent.validate_plan
    def cancelled(plan):
        value=validate(plan)
        event.set()
        return value
    monkeypatch.setattr(motor_intent,'validate_plan',cancelled)
    r=describe_experience(tmp_path,ident,budget=budget)
    assert r['status']=='CANCELLED_OR_EXPIRED' and 'stages' not in r
    assert not r['execution_authorized'] and path.read_bytes()==before
    opened.assert_called_once()


def test_memory_recall_reports_bounded_search_without_claiming_absence(tmp_path):
    path=setup_hmem(tmp_path)
    with closing(sqlite3.connect(path)) as conn,conn:
        conn.execute('DELETE FROM hmem_nodes')
        conn.executemany('INSERT INTO hmem_nodes VALUES (?,?,?,?)',
            [('old','raridade',0,'{}')]+[(str(i),'fixture',i,'{}') for i in range(1,5000)])
    before=path.read_bytes()
    full=recall(tmp_path,'raridade')
    source=next(s for s in full['sources'] if s['table']=='hmem_nodes')
    assert source['scanned']==5000 and not source['possibly_truncated']
    assert not full['search_truncated'] and [r['id'] for r in full['matches']]==['old']
    assert path.read_bytes()==before
    with closing(sqlite3.connect(path)) as conn,conn:
        conn.execute('INSERT INTO hmem_nodes VALUES (?,?,?,?)',('new','fixture',5000,'{}'))
    before=path.read_bytes()
    limited=recall(tmp_path,'raridade')
    source=next(s for s in limited['sources'] if s['table']=='hmem_nodes')
    assert source['scanned']==5000 and source['possibly_truncated']
    assert limited['search_truncated'] and limited['matches']==[]
    assert not limited['execution_authorized'] and path.read_bytes()==before


def test_route_receipts_distinguish_attestation_from_recorded_step_evidence(tmp_path):
    import numpy as np
    from pdag_engine import MyelinatedPDAGEngine
    path=tmp_path/'core1_pdag.db'
    demonstrated='trajectory:abrir teste'
    attested='trajectory:rota teste'
    first=MyelinatedPDAGEngine(str(path),max_nodes=16,dim=16)
    try:
        steps=[{'acao':'CLICK','feedback':{'lambda_obs':1,'ncd_real':.5,'observed_hwnd':7}}]
        assert first.record_demonstration(demonstrated,'abrir teste',{'passos':steps})
        assert first.record_user_confirmed_route(attested,'rota teste',{'passos':steps},
                         np.ones(first.dim,dtype=np.complex64),None)
        assert first.flush_pending_writes(5.)
    finally:first.close()
    second=MyelinatedPDAGEngine(str(path),max_nodes=16,dim=16)
    try:
        with closing(sqlite3.connect(path)) as conn:before=tuple(conn.iterdump())
        for key,objective,kind in [(demonstrated,'abrir teste','RECORDED_STEP_FEEDBACK'),
                                  (attested,'rota teste','HUMAN_ATTESTATION')]:
            record=read_record(tmp_path,'pdag_nodes',key)
            meta=record['route_provenance']
            proposal=second.propose_verified_procedure(key,{'hwnd':80,'pid':90},
                                                      expected_intent=objective)
            assert meta['historical_evidence_kind']==proposal['historical_evidence_kind']==kind
            assert meta['route_spec_sha256']==proposal['route_spec_sha256']
            assert meta['route_version']==proposal['route_version']
            assert not proposal['live_context_verified'] and not meta['live_context_verified']
            assert not proposal['execution_authorized'] and proposal['context_revalidation_required']
        with closing(sqlite3.connect(path)) as conn:assert tuple(conn.iterdump())==before
    finally:second.close()


def test_historical_evidence_never_invents_step_feedback():
    from memory_recall import historical_route_evidence
    assert historical_route_evidence(None)=='UNCONFIRMED'
    assert historical_route_evidence({'passos':[{'acao':'CLICK'}]})=='STORED_ROUTE_ONLY'
    assert historical_route_evidence({'passos':[{'feedback':{'lambda_obs':True,
        'ncd_real':.5,'observed_hwnd':7}}]})=='STORED_ROUTE_ONLY'
    assert historical_route_evidence({'passos':[{'feedback':{'lambda_obs':1,
        'ncd_real':1.1,'observed_hwnd':7}}]})=='STORED_ROUTE_ONLY'
    assert historical_route_evidence({'evidence_source':'HUMAN_CONFIRMATION',
        'passos':[{'acao':'CLICK'}]})=='HUMAN_ATTESTATION'
