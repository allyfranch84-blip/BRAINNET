"""W7d.1 integration probe for the pinned D1 checkout, not the runtime.

Uses a disposable SQLite H-MEM concept index, synthetic source proposals,
the actual D1 evaluate and the actual FHRR motor. No kernel or LLM.
"""
import hashlib
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from concept_association import evaluate
from moac_conceptual_memory import ConceptualIndex
from hyperdimensional import FHRRHyperdimensionalEngine
from wave_auxiliary_budget import WaveAuxiliaryBudget
from wave_hypothesis import propose

SCOPE = 'w7d-probe'
LEFT, RIGHT = 'instrumento alfa', 'instrumento beta'


def store(index, n, subject, predicate, obj, *, polarity='positive', qualifier=None, scope=SCOPE):
    sentence = f'{subject} {predicate} {obj}.'
    if polarity == 'negative':
        sentence = f'{subject} não {predicate} {obj}.'
    roles = dict(subject=subject, predicate=predicate, object=obj, polarity=polarity)
    if qualifier is not None:
        roles['qualifier'] = qualifier
    index.ingest(scope, kind='document', reference=f'ac01:fixture:{n}',
                 label='synthetic probe', text=sentence,
                 proposals=[dict(kind='relation', roles=roles, gloss='',
                                 start=0, end=len(sentence))])


def prepare(path):
    index = ConceptualIndex(path)
    for n, (sub, pred, obj) in enumerate([
        (LEFT, 'has_part', 'haste'), (LEFT, 'has_function', 'riscar'),
        (RIGHT, 'has_part', 'cabo'), (RIGHT, 'has_function', 'pintar'),
        (RIGHT, 'has_part', 'cerdas'), (RIGHT, 'has_material', 'cerdas'),
    ]):
        store(index,n,sub,pred,obj)
    # Cross-scope exact names must not become candidate evidence.
    store(index,100,RIGHT,'has_function','privado',scope='other-scope')
    return index


def get_state(reader):
    return evaluate(reader,SCOPE,LEFT,RIGHT,lambda:None)


def select(state, **kwargs):
    return propose(state,scope=SCOPE,scope_allowed=lambda s:s==SCOPE,
                   check=lambda:None,**kwargs)


def validate(reader):
    state = get_state(reader)
    assert state['status']=='NO_CONNECTION'
    assert state['association'] is None
    result = select(state)
    assert result['status']=='PROPOSALS' and result['candidate_count']==2
    assert result['proposals'][0]['kind']=='POSSIBLE_ROLE_ANALOGY'
    matches=result['proposals'][0]['correspondences']
    # The exact winner should match the simple two-role neighborhood,
    # rather than the distractor with additional has_material support.
    assert {m['right_neighbor'] for m in matches}=={'cabo','pintar'}
    for proposal in result['proposals']:
        assert not proposal['facts_verified'] and not proposal['action_authorized']
        for match in proposal['correspondences']:
            assert len(match['premises'])==2
            for premise in match['premises']:
                assert premise['scope']==SCOPE
                assert reader.evidence(SCOPE,premise['unit_id'])
                assert 'privado' not in (premise['subject'],premise['object'])
    return result


def p95(values):
    return sorted(values)[(95*len(values)+99)//100-1]


def benchmark(reader):
    # Predeclared 40 paired repetitions of the same controlled fixture.
    # Both paths include fresh D1 recovery, validation, exact selection
    # and projection. Shadow additionally includes gate and FHRR ranking.
    # This measures incremental cost, NOT standalone method superiority
    # or natural semantic relevance. No model calls or hardware capture.
    engine=FHRRHyperdimensionalEngine(dimension=10000)
    gate=WaveAuxiliaryBudget(task_reader=lambda:None)
    times={'exact':[],'exact_plus_shadow':[]}
    compared=agreement=0
    for i in range(40):
        results={}
        for mode in (('exact','exact_plus_shadow') if i%2==0 else
                     ('exact_plus_shadow','exact')):
            t=perf_counter()
            state=get_state(reader)
            kwargs=dict(engine=engine,auxiliary=gate.session()) if mode=='exact_plus_shadow' else {}
            results[mode]=select(state,**kwargs)
            times[mode].append((perf_counter()-t)*1000)
        base,shadow=results['exact'],results['exact_plus_shadow']
        assert base['status']==shadow['status']=='PROPOSALS'
        assert base['proposals']==shadow['proposals']
        if shadow['comparison']=='SHADOW_COMPARED':
            compared+=1
            agreement+=int(base['proposals'][0]==shadow['shadow_proposals'][0])
    return dict(paired_repetitions=40, dimensions=10000, shadow_compared=compared,
                top1_agreement_with_exact=agreement,
                timing_ms={k:dict(p50=median(v),p95=p95(v)) for k,v in times.items()},
                llm_calls=0, actual_natural_quality_measured=False,
                resource_memory_measured=False, standalone_fhrr_measured=False)


def main():
    with TemporaryDirectory(prefix='w7d-d1-') as tmp:
        path=Path(tmp)/'concepts.db'
        writer=prepare(path)
        reader=ConceptualIndex(path,read_only=True)
        digest=lambda:hashlib.sha256(path.read_bytes()).hexdigest()
        before=digest()
        validate(reader)
        report=benchmark(reader)
        assert digest()==before
        # Real D1 rejection counters must cause abstention, not invented
        # counterevidence. These writes affect only the disposable fixture.
        store(writer,200,RIGHT,'has_part','cabo',polarity='negative')
        negative=get_state(reader)
        assert negative['profiles'][1]['negative_count']>0
        assert select(negative)['status']=='BLOCKED_EVIDENCE'
        store(writer,201,LEFT,'has_part','haste',qualifier='conditional')
        qualified=get_state(reader)
        assert qualified['profiles'][0]['qualified_count']>0
        assert select(qualified)['status']=='BLOCKED_EVIDENCE'
        print('W7D_D1_PROBE '+json.dumps(dict(status='CONTROLLED_PASS',
                     read_only_db_unchanged=True, real_d1=True, synthetic_sources=True,
                     negative_and_qualified_blocked=True, **report),sort_keys=True))


if __name__=='__main__':
    main()
