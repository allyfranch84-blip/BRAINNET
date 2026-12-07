"""W7d.1 contract fixtures; real motor in the FHRR comparison test."""
import copy
import itertools
import pytest
from wave_hypothesis import propose, MAX_EDGES
from wave_auxiliary_budget import WaveAuxiliaryBudget

SCOPE = 'chat-fixture'

def edge(node, role, neighbor, unit, *, incoming=False, scope=SCOPE):
    return dict(kind='relation', node=node, neighbor=neighbor, role=role,
                subject=neighbor if incoming else node, object=node if incoming else neighbor,
                unit_id=unit, source_id='src-'+unit, reference='ac01:fixture:'+unit,
                scope=scope, evidence='synthetic premise', label='fixture')

def state(left=None, right=None):
    if left is None:
        left = [edge('a','part','x','1'), edge('a','function','y','2')]
    if right is None:
        right = [edge('b','part','u','3'), edge('b','function','v','4')]
    return dict(schema='mcoa.association.v1', objective='RELATE_CONCEPTS',
                status='NO_CONNECTION', profiles=[
                    dict(concept=n, status='CANDIDATES' if rows else 'NO_USABLE_CANDIDATES',
                         edges=rows, negative_count=0, qualified_count=0)
                    for n,rows in [('a',left),('b',right)]],
                facts_verified=False, identity_verified=False, action_authorized=False)

def run(s, **kwargs):
    return propose(s, scope=SCOPE, scope_allowed=kwargs.pop('scope_allowed',lambda x:x==SCOPE),
                   check=kwargs.pop('check',lambda:None), clock=kwargs.pop('clock',lambda:0.), **kwargs)

def test_proposal_without_common_neighbor_preserves_four_premises():
    s = state()
    before = copy.deepcopy(s)
    r = run(s)
    assert r['status'] == 'PROPOSALS' and r['candidate_count'] == 1
    p = r['proposals'][0]
    assert p['kind'] == 'POSSIBLE_ROLE_ANALOGY'
    assert {m['predicate'] for m in p['correspondences']} == {'part','function'}
    assert {e['unit_id'] for m in p['correspondences'] for e in m['premises']} == {'1','2','3','4'}
    assert not any(p[k] for k in ('facts_verified','identity_verified','action_authorized'))
    assert s == before and r['time_context']=='TIME_UNAVAILABLE'
    assert r['shadow_proposals']==[]

@pytest.mark.parametrize('field,value', [('negative_count',1),('qualified_count',1),
                                        ('negative_count',None),('status','TRUNCATED'),
                                        ('status','AMBIGUOUS_SOURCE')])
def test_blocked_profiles(field,value):
    s=state();s['profiles'][1][field]=value
    assert run(s)['status']=='BLOCKED_EVIDENCE'

def test_direction_and_incidence_are_not_a_bag_of_predicates():
    right=[edge('b','part','u','3',incoming=True),edge('b','function','v','4')]
    assert run(state(right=right))['status']=='NO_SUPPORTED_PATTERN'
    right=[edge('b','part','u','3'),edge('b','function','u','4')]
    assert run(state(right=right))['status']=='NO_SUPPORTED_PATTERN'
    left=[edge('a','part','x','1'),edge('a','function','x','2')]
    assert run(state(left,right))['status']=='PROPOSALS'

def test_facets_not_assertions_and_direct_relation_not_two_premises():
    s=state();s['profiles'][0]['edges'][0]['kind']='facet'
    assert run(s)['status']=='NO_SUPPORTED_PATTERN'
    s=state();s['profiles'][0]['edges'][0]=edge('a','part','b','1')
    assert run(s)['status']=='NO_SUPPORTED_PATTERN'

def test_scope_revocation_malformed_and_conflicting_units():
    s=state();s['profiles'][1]['edges'][0]['scope']='other'
    assert run(s)['status']=='SCOPE_REJECTED'
    s=state();s['profiles'][1]['edges'][0]['neighbor']='wrong'
    assert run(s)['status']=='INVALID_REQUEST'
    s=state();s['profiles'][0]['edges'][1]['unit_id']='1'
    assert run(s)['status']=='BLOCKED_EVIDENCE'
    assert run(state(),scope_allowed=lambda _:False)['proposals']==[]

def test_duplicate_units_and_permutation_do_not_change_proposal():
    s=state();s['profiles'][0]['edges'].append(copy.deepcopy(s['profiles'][0]['edges'][0]))
    assert run(s)==run(state())
    for p in s['profiles']:p['edges'].reverse()
    assert run(s)==run(state())

def test_limits_empty_and_cooperative_cancellation():
    s=state(left=[edge('a','part',str(i),str(i+10)) for i in range(MAX_EDGES+1)])
    assert run(s)['status']=='INCOMPLETE'
    assert run(state(left=[]))['status']=='INSUFFICIENT_EVIDENCE'
    times=iter([0.,.030])
    assert run(state(),clock=lambda:next(times,.030))['status']=='INCOMPLETE'
    def cancelled():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):run(state(),check=cancelled)

def test_independent_incidence_oracle_exhaustive_binary_patterns():
    # Independent oracle: two named predicates, enumerate all assignments
    # to two neighbors and both directions, compare the equality partition
    # of participants and direction tuple. No ranker used for expected value.
    for l,r in itertools.product(itertools.product(range(2),repeat=4),repeat=2):
        def rows(n,pattern):
            return [edge(n,p,n+str(pattern[i]),n+str(i)+'unit',
                         incoming=bool(pattern[i+2])) for i,p in enumerate(('part','function'))]
        expected=(l[0]==l[1])==(r[0]==r[1]) and l[2:]==r[2:]
        assert (run(state(rows('a',l),rows('b',r)))['status']=='PROPOSALS')==expected

def test_real_fhrr_shadow_and_budget_pressure():
    from hyperdimensional import FHRRHyperdimensionalEngine
    engine=FHRRHyperdimensionalEngine(dimension=256)
    s=state(right=[edge('b','part','u','3'),edge('b','function','v','4'),
                   edge('b','part','z','5')])
    baseline=run(s)
    gate=WaveAuxiliaryBudget(clock=lambda:0.,task_reader=lambda:None)
    r=run(s,engine=engine,auxiliary=gate.session())
    assert r['comparison']=='SHADOW_COMPARED'
    assert r['proposals']==baseline['proposals']
    assert r['candidate_count']==2
    assert all(p in r['proposals'] for p in r['shadow_proposals'])
    blocked=WaveAuxiliaryBudget(clock=lambda:0.,task_reader=lambda:None,
                                receipt_reader=lambda:{'state':'CRITICAL'})
    r=run(s,engine=engine,auxiliary=blocked.session())
    assert r['comparison']=='UNAVAILABLE' and r['proposals']==baseline['proposals']
    assert not r['shadow_proposals']

def test_public_revocation_and_shadow_never_override_exact():
    s=state()
    e=s['profiles'][1]['edges'][0]
    e.update(scope='semantic-public',reference='https://pt.wikipedia.org/?oldid=123')
    calls=[]
    def allowed(scope):
        if scope==SCOPE:return True
        calls.append(scope)
        return len(calls)==1
    assert run(s,scope_allowed=allowed)['status']=='SCOPE_REJECTED'
    class Broken:
        def run(self,fn):return None
    r=run(state(),engine=object(),auxiliary=Broken())
    assert r['comparison']=='UNAVAILABLE' and r['proposals']==run(state())['proposals']
