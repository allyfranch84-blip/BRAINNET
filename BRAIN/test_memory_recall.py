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
