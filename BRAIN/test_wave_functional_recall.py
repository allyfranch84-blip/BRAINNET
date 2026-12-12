from dataclasses import dataclass, replace
from hashlib import sha256
from types import SimpleNamespace
from time import monotonic
import numpy as np
import pytest
from wave_auxiliary_budget import WaveAuxiliaryBudget
from wave_functional_recall import contextual_recall

@dataclass(frozen=True)
class Relation:
    scope:str='scope-a'
    subject:str='neurônio'
    predicate:str='has_part'
    object:str='axônio'
    negative:bool=False

@dataclass(frozen=True)
class Candidate:
    relation:Relation
    object_surface:str
    source:str='PUBLIC_SOURCE_UNVERIFIED'
    source_span:str='Trecho de teste preservado.'
    source_url:str='https://example.org/fixture'
    source_title:str='Fixture'

class Engine:
    dim=1024
    def generate_vector(self,label):
        seed=int.from_bytes(sha256(label.encode()).digest()[:8],'little')
        phases=np.random.default_rng(seed).uniform(-np.pi,np.pi,self.dim).astype(np.float32)
        return np.exp(1j*phases).astype(np.complex64)


def row(word,predicate='has_part',**kw):
    return Candidate(Relation(object=word,predicate=predicate,**kw),word)


def setup():
    return (row('célula','is_a'),row('axônio'),row('dendrito'),row('sinapse','has_function'))


def planner(topic,rows):
    return None,[{'object':c.relation.object,'source':c.source_url,'span':c.source_span} for c in rows],sorted({c.source_url for c in rows})


def run(rows,question='neurônio dendrito',engine=None,gate=None,clock=lambda:0.,check_plan=planner):
    return contextual_recall(rows,'neurônio',question,engine or Engine(),
        auxiliary=gate or WaveAuxiliaryBudget(task_reader=lambda:None),planner=check_plan,clock=clock)


def test_positive_changes_real_return_not_just_receipt():
    rows=setup(); selected,r=run(rows)
    assert selected==(rows[0],rows[2],rows[1],rows[3])
    assert all(any(a is b for b in rows) for a in selected)
    assert r['status']=='REORDERED' and r['order_changed']
    assert not r['facts_verified'] and not r['action_authorized']
    assert 'dendrito' not in repr(r)


def test_no_context_and_unrelated_query_keep_baseline():
    rows=setup()
    for question in ('O que é um neurônio?','neurônio oceano'):
        selected,r=run(rows,question)
        assert selected is rows and not r['order_changed']


@pytest.mark.parametrize('change',[{'source':'MODEL_OUTPUT_UNVERIFIED'},{'source_url':'https://example.org/other'}])
def test_mixed_sources_do_not_merge(change):
    rows=setup(); rows=(rows[0],rows[1],replace(rows[2],**change),rows[3])
    assert run(rows)[0] is rows


def test_other_scope_and_negation_keep_baseline():
    base=setup()
    for variant in (replace(base[2].relation,scope='scope-b'),replace(base[2].relation,negative=True)):
        rows=(base[0],base[1],replace(base[2],relation=variant),base[3])
        assert run(rows)[0] is rows


def test_pressure_cancel_and_missing_gate_skip():
    rows=setup()
    from threading import Event
    event=Event();event.set()
    gates=(WaveAuxiliaryBudget(task_reader=lambda:None,receipt_reader=lambda:{'state':'CRITICAL'}),
           WaveAuxiliaryBudget(task_reader=lambda:SimpleNamespace(cancellation_event=event,deadline_monotonic=1000)))
    for gate in gates:
        selected,r=run(rows,gate=gate)
        assert selected is rows and r['status']=='BASELINE_FALLBACK'
    assert contextual_recall(rows,'neurônio','neurônio dendrito',Engine(),auxiliary=None)[0] is rows


def test_deadline_and_bad_vectors_keep_baseline():
    rows=setup(); now=[0.]
    class Slow(Engine):
        def generate_vector(self,label):
            now[0]+=.03
            return super().generate_vector(label)
    class Invalid(Engine):
        def generate_vector(self,label):return np.zeros(self.dim)
    assert run(rows,engine=Slow(),clock=lambda:now[0])[0] is rows
    assert run(rows,engine=Invalid())[0] is rows


def test_capacity_and_duplicates_preserve_plan_baseline():
    rows=tuple(row(str(i)) for i in range(7))
    assert run(rows)[0] is rows
    rows=(row('axônio'),row('axônio'),row('dendrito'))
    assert run(rows)[0] is rows


def test_nonadjacent_groups_not_crossed_and_definition_unchanged():
    rows=(row('axônio'),row('célula','is_a'),row('dendrito'))
    assert run(rows)[0] is rows


def test_bare_definition_prompt_can_reorder_on_specific_topic_terms():
    rows=tuple(replace(c,relation=replace(c.relation,subject='neurônio motor')) for c in (
        row('célula','is_a'),row('axônio'),row('terminal motor')))
    chosen,receipt=contextual_recall(rows,'neurônio motor','O que é um neurônio motor?',Engine(),
        auxiliary=WaveAuxiliaryBudget(task_reader=lambda:None),planner=planner)
    assert chosen==(rows[0],rows[2],rows[1])
    assert receipt['order_changed']


def test_plan_evidence_changed_and_missing_plan_check_fall_back():
    rows=setup()
    def order_sensitive(topic,items):
        return None,[{'object':items[1].relation.object}],['https://example.org/fixture']
    chosen,r=run(rows,check_plan=order_sensitive)
    assert chosen is rows and r['status']=='PLAN_EVIDENCE_CHANGED'
    chosen,r=run(rows,check_plan=None)
    assert chosen is rows and r['status']=='PLAN_CHECK_UNAVAILABLE'


def test_plan_failure_falls_back_without_claiming_success():
    rows=setup()
    def broken(*args):raise ValueError('invalid plan')
    chosen,r=run(rows,check_plan=broken)
    assert chosen is rows and r['status']=='BASELINE_FALLBACK'



@pytest.mark.parametrize('bits',[4,6,8])
def test_quantized_recall_real_result_exact_promotion_and_payload(bits):
    rows=setup()
    chosen,receipt=contextual_recall(rows,'neurônio','neurônio dendrito',Engine(),
        auxiliary=WaveAuxiliaryBudget(task_reader=lambda:None),planner=planner,
        clock=lambda:0.,quantized_bits=bits)
    assert chosen==(rows[0],rows[2],rows[1],rows[3])
    r=receipt['quantization']
    assert r['bits']==bits and r['quantized_scores']>=2
    assert r['exact_pair_checks']>=1 and r['exact_promotions']>=1
    assert r['term_payload_bytes']==r['term_packets']*(1024*bits//8)
    assert r['term_payload_bytes']<r['equivalent_complex_payload_bytes']
    assert not receipt['action_authorized']


def test_quantized_recall_cannot_promote_on_false_approximate_score(monkeypatch):
    from qfhrr_core import DensePhaseQuantizer
    rows=setup()
    # The original scores do not justify promotion, despite a fabricated
    # favorable quantized score. Both candidates match a query term.
    class Same(Engine):
        def generate_vector(self,label):
            return np.ones(self.dim,dtype=np.complex64)
    scores=iter([-.9,.9])
    monkeypatch.setattr(DensePhaseQuantizer,'similarity',lambda *a:next(scores))
    chosen,receipt=contextual_recall(rows,'neurônio','neurônio axônio dendrito',Same(),
        auxiliary=WaveAuxiliaryBudget(task_reader=lambda:None),planner=planner,
        clock=lambda:0.,quantized_bits=8)
    assert chosen is rows
    assert receipt['quantization']['exact_pair_checks']==1
    assert receipt['quantization']['exact_promotions']==0


def test_quantized_recall_failure_and_pressure_preserve_rows(monkeypatch):
    from qfhrr_core import DensePhaseQuantizer
    rows=setup()
    def fail(*args):raise ValueError('codec failure')
    monkeypatch.setattr(DensePhaseQuantizer,'pack',fail)
    chosen,receipt=contextual_recall(rows,'neurônio','neurônio dendrito',Engine(),
        auxiliary=WaveAuxiliaryBudget(task_reader=lambda:None),planner=planner,
        clock=lambda:0.,quantized_bits=8)
    assert chosen is rows and receipt['status']=='BASELINE_FALLBACK'
    chosen,receipt=contextual_recall(rows,'neurônio','neurônio dendrito',Engine(),
        auxiliary=WaveAuxiliaryBudget(task_reader=lambda:None,receipt_reader=lambda:{'state':'CRITICAL'}),
        planner=planner,clock=lambda:0.,quantized_bits=8)
    assert chosen is rows and receipt['quantization']['term_packets']==0
