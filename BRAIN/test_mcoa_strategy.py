"""D2.2 control-flow tests with explicit fake index and acquisition adapters.

These tests do not verify HMEM, network or the kernel bridge.
"""
from copy import deepcopy
import pytest
import mcoa_gap_research as gap

QUESTION='Qual a relação entre Nera e Zota?'
SOURCE={'title':'Zota','url':'https://pt.wikipedia.org/?oldid=124','extract':'Zota contém programação.'}


def state(status='INSUFFICIENT_COVERAGE',left='CANDIDATES',right='NO_USABLE_CANDIDATES'):
    return {'schema':'mcoa.association.v1','status':status,'association':None,
            'profiles':[{'concept':name,'status':kind,'negative_count':0,'qualified_count':0}
                        for name,kind in [('nera',left),('zota',right)]]}


class Index:
    def __init__(self,rows=None):self.rows=rows or {}
    def public_sources(self,term,**kwargs):return self.rows.get(term,())


def run(current,**overrides):
    def forbidden(*args):raise AssertionError('unexpected effect')
    opts=dict(lookup=forbidden,store=forbidden,live=lambda:True,check=lambda:None,emit=lambda *a:None)
    index=overrides.pop('index',Index());opts.update(overrides)
    return gap.resolve_gaps(QUESTION,current,index,'chat-a',**opts)


@pytest.mark.parametrize('kind,expected', [('AMBIGUOUS_SOURCE','STOP_IDENTITY_AMBIGUOUS'),('TRUNCATED','STOP_TRUNCATED')])
def test_blocked_stops_without_effect(kind,expected):
    original=state('BLOCKED_EVIDENCE',right=kind)
    updated,r,s=run(original)
    assert updated==original and r['stop_reason']==expected
    assert r['status']=='INCOMPLETE' and r['lookup_count']==0 and not s


@pytest.mark.parametrize('key',['negative_count','qualified_count'])
def test_negative_or_qualified_evidence_is_not_overwritten(key):
    original=state();original['profiles'][0][key]=1
    updated,r,s=run(original)
    assert r['stop_reason']=='STOP_EVIDENCE_REVIEW' and not r['attempts'] and not s
    assert updated==original


def test_known_concepts_without_archive_do_not_search_internet():
    original=state('NO_CONNECTION',right='CANDIDATES')
    _,r,s=run(original)
    assert r['strategies']==['REEXTRACT_ARCHIVE']
    assert [a['status'] for a in r['attempts']]==['NO_ARCHIVED_SOURCE']*2
    assert r['lookup_count']==0 and r['status']=='INCOMPLETE' and not s


def test_archive_reextraction_can_change_selected_path(monkeypatch):
    original=state('NO_CONNECTION',right='CANDIDATES')
    recovered=deepcopy(original);recovered.update(status='CONNECTION_CANDIDATES',association={'paths':[{}]})
    monkeypatch.setattr(gap,'source_candidates',lambda *a:([object()],{}))
    monkeypatch.setattr(gap,'evaluate',lambda *a:recovered)
    written=[]
    updated,r,s=run(original,index=Index({'zota':(SOURCE,)}),store=lambda src,c:written.append(src) or 1)
    assert updated is recovered and r['status']=='CONNECTION_CANDIDATES'
    assert r['strategies']==['REEXTRACT_ARCHIVE','REUSE_CONNECTION'] and r['lookup_count']==0
    assert written==[SOURCE] and s==[SOURCE] and r['units_added']==1 and r['reevaluated']
    assert not r['facts_verified'] and not r['action_authorized']


def test_replans_after_admission_instead_of_reusing_stale_targets(monkeypatch):
    original=state(left='NO_USABLE_CANDIDATES')
    complete=state('NO_CONNECTION',right='CANDIDATES')
    nera={**SOURCE,'title':'Nera'}
    monkeypatch.setattr(gap,'source_candidates',lambda *a:([object()],{}))
    monkeypatch.setattr(gap,'evaluate',lambda *a:complete)
    calls=[]
    def lookup(term):
        calls.append(term);return {'status':'SOURCES_FOUND','sources':[nera]}
    _,r,_=run(original,lookup=lookup,store=lambda *a:1)
    assert calls==['nera'] and r['lookup_count']==1
    assert r['strategies']==['ACQUIRE_MISSING','REEXTRACT_ARCHIVE']
    assert r['attempts'][1]['status']=='NO_ARCHIVED_SOURCE'


def test_archive_without_extractable_relations_does_not_write(monkeypatch):
    monkeypatch.setattr(gap,'source_candidates',lambda *a:([],{}))
    _,r,s=run(state(),index=Index({'zota':(SOURCE,)}))
    assert r['attempts'][0]['status']=='NO_EXTRACTABLE_RELATIONS'
    assert r['lookup_count']==0 and r['units_added']==0 and s==[SOURCE]


def test_io_error_stops_instead_of_triggering_another_strategy():
    def lookup(term):raise OSError('fixture failure')
    _,r,s=run(state(),lookup=lookup)
    assert r['stop_reason']=='OPERATION_ERROR' and r['lookup_count']==1
    assert r['attempts'][0]['status']=='OPERATION_ERROR' and not s


def test_budget_exception_is_not_swallowed():
    class Cancelled(RuntimeError):pass
    def check():raise Cancelled()
    with pytest.raises(Cancelled):run(state(),check=check)
