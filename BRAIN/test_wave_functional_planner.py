"""W7a.2: actual MOAC planner contracts, frozen synthetic relation fixtures."""
from dataclasses import replace
from hashlib import sha256
import numpy as np
import pytest
from abstract_understanding import Relation
from moac_semantic import Candidate, canonical
from moac_vehicle import memory_plan, expand_memory_plan, realize, verify_realization
from wave_auxiliary_budget import WaveAuxiliaryBudget
from wave_functional_recall import contextual_recall, _words


class PhasorFixture:
    dim = 10000

    def generate_vector(self, label):
        seed = int.from_bytes(sha256(label.encode()).digest()[:8], 'little')
        phase = np.random.default_rng(seed).uniform(-np.pi, np.pi, self.dim).astype(np.float32)
        return np.exp(1j * phase).astype(np.complex64)


def gate(pressure=None):
    return WaveAuxiliaryBudget(task_reader=lambda: None,
        receipt_reader=lambda: {'state': pressure} if pressure else None)


def candidate(subject, predicate, obj, *, source=1, scope='candidate:fixture'):
    verb = {'is_a': 'é', 'has_part': 'possui', 'has_function': 'tem como função'}[predicate]
    return Candidate(Relation(subject, predicate, canonical(obj), scope), subject, obj,
        'PUBLIC_SOURCE_UNVERIFIED', f'{subject} {verb} {obj}.',
        f'https://pt.wikipedia.org/?oldid={source}', subject, subject)


def root(topic, a, b):
    return (candidate(topic, 'is_a', 'estrutura'), candidate(topic, 'has_part', a),
            candidate(topic, 'has_part', b))


def rank(rows, topic, question, *, pressure=None):
    return contextual_recall(rows, topic, question, PhasorFixture(),
        auxiliary=gate(pressure), planner=memory_plan, clock=lambda: 0.)


def lexical(rows, topic, question):
    """Deterministic lexical comparator, same contiguous eligible group."""
    q = _words(question) - _words(topic) or _words(topic)
    # For this frozen fixture corpus, all rows satisfy the same-source gate;
    # definition stays fixed, the two parts are the only eligible group.
    return rows[:1] + tuple(sorted(rows[1:], key=lambda c: -len(q & _words(c.object_surface))))


# Natural bare questions, matching the existing ordinary definition route.
# Labels are explicit lexical salience targets, NOT independent semantic truth.
CASES = (
    ('neurônio motor', 'axônio', 'terminal motor', 'O que é um neurônio motor?', 'terminal motor'),
    ('motor elétrico', 'carcaça', 'circuito elétrico', 'O que é um motor elétrico?', 'circuito elétrico'),
    ('célula vegetal', 'núcleo', 'parede vegetal', 'Explique célula vegetal', 'parede vegetal'),
    ('memória visual', 'registro', 'pista visual', 'O que significa memória visual?', 'pista visual'),
    ('sistema solar', 'planetas', 'vento solar', 'O que é o sistema solar?', 'vento solar'),
    ('circuito digital', 'resistor', 'entrada digital', 'Explique circuito digital', 'entrada digital'),
    ('neurônio', 'axônio', 'dendrito', 'O que é um neurônio?', None),
    ('porta', 'dobradiça', 'maçaneta', 'Explique porta', None),
    ('célula', 'núcleo', 'membrana', 'O que é uma célula?', None),
    ('motor', 'carcaça', 'rotor', 'O que significa motor?', None),
    ('memória', 'registro', 'índice', 'Explique memória', None),
    ('circuito', 'resistor', 'capacitor', 'O que é um circuito?', None),
)


@pytest.mark.parametrize('topic,a,b,question,expected', CASES)
def test_frozen_natural_question_contract(topic,a,b,question,expected):
    rows = root(topic,a,b)
    chosen, receipt = rank(rows,topic,question)
    baseline_plan, baseline_refs, baseline_urls = memory_plan(topic,rows)
    selected_plan, selected_refs, selected_urls = memory_plan(topic,chosen)
    assert sorted(map(repr,baseline_refs)) == sorted(map(repr,selected_refs))
    assert baseline_urls == selected_urls
    text, spans = realize(selected_plan)
    assert verify_realization(selected_plan,text,spans)
    if expected is None:
        assert chosen is rows and lexical(rows,topic,question) == rows
    else:
        assert chosen[1].object_surface == expected
        assert lexical(rows,topic,question)[1].object_surface == expected
    assert not receipt['facts_verified'] and not receipt['action_authorized']


def test_root_reordering_changes_bounded_expansion_before_fix():
    topic='neurônio motor'; rows=root(topic,'axônio','terminal motor')
    selected, receipt=rank(rows,topic,'O que é um neurônio motor?')
    assert receipt['order_changed']
    children = {c: (candidate(c,'is_a','componente',source=i+2),)
                for i,c in enumerate(('axônio','terminal motor'))}
    before=expand_memory_plan(topic,rows,lambda name:children.get(name,()),max_lookups=2)
    after=expand_memory_plan(topic,selected,lambda name:children.get(name,()),max_lookups=2)
    assert before[3]['associations'][0]['to']=='axônio'
    assert after[3]['associations'][0]['to']=='terminal motor'
    assert before[2]!=after[2]


def test_apply_after_expansion_preserves_all_sources_and_related_sections():
    from wave_functional_recall import contextual_plan
    topic='neurônio motor'; rows=root(topic,'axônio','terminal motor')
    children = {c: (candidate(c,'is_a','componente',source=i+2),)
                for i,c in enumerate(('axônio','terminal motor'))}
    baseline,refs,urls,expansion=expand_memory_plan(topic,rows,lambda name:children.get(name,()),max_lookups=2)
    selected, receipt=contextual_plan(baseline,rows,topic,'O que é um neurônio motor?',PhasorFixture(),
        auxiliary=gate(),planner=memory_plan,clock=lambda:0.)
    assert receipt['status']=='REORDERED_ROOT_PRESENTATION' and receipt['order_changed']
    assert selected.sections[1][1][0].object=='terminal motor'
    assert selected.sections[2:]==baseline.sections[2:]
    assert expansion['associations'][0]['to']=='axônio'
    assert urls==['https://pt.wikipedia.org/?oldid=1','https://pt.wikipedia.org/?oldid=2']
    assert any(r['subject']=='axônio' for r in refs)
    assert not receipt['expansion_order_changed']
    text,spans=realize(selected)
    assert verify_realization(selected,text,spans)
    assert 'terminal motor e axônio' in text


def test_apply_mismatched_root_and_pressure_fall_back():
    from wave_functional_recall import contextual_plan
    topic='neurônio motor'; rows=root(topic,'axônio','terminal motor')
    baseline=memory_plan(topic,rows)[0]
    other=memory_plan(topic,root(topic,'núcleo','terminal motor'))[0]
    for plan,resource,expected in ((other,None,'BASELINE_PLAN_MISMATCH'),(baseline,'CRITICAL','BASELINE_FALLBACK')):
        selected,receipt=contextual_plan(plan,rows,topic,'O que é um neurônio motor?',PhasorFixture(),
            auxiliary=gate(resource),planner=memory_plan,clock=lambda:0.)
        assert selected is plan and receipt['status']==expected
        assert not receipt['order_changed']


@pytest.mark.parametrize('result_kind', ['valid','empty','plan_error'])
def test_expansion_rechecks_budget_after_recall_even_without_an_eligible_plan(result_kind):
    from moac_vehicle import PlanError
    class BudgetExpired(RuntimeError):
        pass
    expired=False
    calls=[]
    def check():
        if expired:
            raise BudgetExpired('lookup exhausted budget')
    def recall(name):
        nonlocal expired
        calls.append(name)
        expired=True
        if result_kind=='plan_error':
            raise PlanError('NO_RESULT','memory')
        if result_kind=='empty':
            return ()
        return (candidate(name,'is_a','componente',source=2),)
    with pytest.raises(BudgetExpired):
        expand_memory_plan('motor',root('motor','rotor','eixo'),recall,check,max_lookups=1)
    assert len(calls)==1


def test_expansion_rechecks_budget_after_final_parse(monkeypatch):
    import moac_vehicle as vehicle
    class BudgetExpired(RuntimeError):
        pass
    root_rows=root('motor','rotor','eixo')
    prepared=vehicle.memory_plan('motor',root_rows)
    monkeypatch.setattr(vehicle,'memory_plan',lambda *a,**k: prepared)
    original=vehicle.parse_plan
    expired=False
    def parse(raw):
        nonlocal expired
        result=original(raw)
        expired=True
        return result
    def check():
        if expired:
            raise BudgetExpired('parse exhausted budget')
    monkeypatch.setattr(vehicle,'parse_plan',parse)
    with pytest.raises(BudgetExpired):
        expand_memory_plan('motor',root('motor','rotor','eixo'),lambda name: (),check,max_lookups=0)


@pytest.mark.parametrize('subject,verb,number', [
    ('Bateria','tem como função','singular'),
    ('Bateria','tem a função de','singular'),
    ('Bateria','serve para','singular'),
    ('Baterias','têm como função','plural'),
    ('Baterias','têm a função de','plural'),
    ('Baterias','servem para','plural'),
])
def test_public_function_extraction_reaches_existing_moac_realizer(subject,verb,number):
    from moac_semantic import source_candidates
    span=f'{subject} {verb} armazenar energia.'
    rows,_=source_candidates([{'title':'Bateria','extract':span,
        'url':'https://pt.wikipedia.org/?oldid=42'}],'candidate:fixture')
    assert len(rows)==1 and rows[0].relation.predicate=='has_function'
    plan,refs,urls=memory_plan('bateria',rows)
    claim=plan.sections[0][1][0]
    assert (claim.number,claim.predicate,claim.object)==(number,'has_function','armazenar energia')
    assert refs[0]['span']==span and refs[0]['url']==urls[0]
    text,spans=realize(plan)
    assert verify_realization(plan,text,spans)
    assert ('têm como função' if number=='plural' else 'tem como função') in text


def test_function_candidate_cannot_use_copular_evidence_as_function_verb():
    from moac_vehicle import PlanError
    row=candidate('bateria','has_function','armazenar energia')
    row=replace(row,source_span='bateria é uma ferramenta.')
    with pytest.raises(PlanError,match='NO_REUSABLE_SOURCE_RELATIONS'):
        memory_plan('bateria',(row,))


def test_qualified_article_reuses_internal_subject_without_creating_bare_alias():
    from moac_semantic import source_candidates
    from moac_vehicle import PlanError
    records=[
        {'title':'Banco (móvel)','extract':'Banco é um assento.',
         'url':'https://pt.wikipedia.org/?oldid=43'},
        {'title':'Banco (finanças)','extract':'Banco é uma instituição financeira.',
         'url':'https://pt.wikipedia.org/?oldid=44'},
    ]
    groups=[source_candidates([row],'candidate:fixture')[0] for row in records]
    assert all(len(group)==1 for group in groups)
    rows=groups[0]+groups[1]
    assert all(not row.source_alias for row in rows)
    for record,group in zip(records,groups):
        plan,refs,urls=memory_plan(record['title'],rows)
        assert len(refs)==1 and refs[0]['subject']==canonical(record['title'])
        assert refs[0]['span']==record['extract'] and urls==[record['url']]
        assert plan.sections[0][1][0].object==group[0].object_surface
        text,spans=realize(plan)
        assert verify_realization(plan,text,spans)
    with pytest.raises(PlanError,match='NO_REUSABLE_SOURCE_RELATIONS'):
        memory_plan('Banco',rows)


def test_qualified_surface_requires_consistent_article_title():
    from moac_semantic import source_candidates
    from moac_vehicle import PlanError
    rows,_=source_candidates([{'title':'Banco (móvel)','extract':'Banco é um assento.',
        'url':'https://pt.wikipedia.org/?oldid=43'}],'candidate:fixture')
    assert len(rows)==1
    corrupted=replace(rows[0],source_title='Banco (finanças)')
    with pytest.raises(PlanError,match='NO_REUSABLE_SOURCE_RELATIONS'):
        memory_plan('Banco (móvel)',(corrupted,))


@pytest.mark.parametrize('subject,verb,number',[
    ('Bateria','é constituída por','singular'),
    ('Motor','é constituído por','singular'),
    ('Bateria','é formada por','singular'),
    ('Motor','é formado por','singular'),
    ('Baterias','possuem','plural'),
])
def test_public_component_acquisition_reaches_moac(subject,verb,number):
    from moac_semantic import source_candidates
    topic=subject[:-1] if number=='plural' else subject
    span=f'{subject} {verb} um rotor.'
    rows,_=source_candidates([{'title':topic,'extract':span,
        'url':'https://pt.wikipedia.org/?oldid=45'}],'candidate:fixture')
    assert len(rows)==1 and rows[0].relation.predicate=='has_part'
    plan,refs,urls=memory_plan(topic,rows)
    claim=plan.sections[0][1][0]
    assert claim.predicate=='has_part' and claim.number==number
    assert claim.object=='um rotor' and refs[0]['span']==span
    assert urls==['https://pt.wikipedia.org/?oldid=45']
    text,spans=realize(plan)
    assert verify_realization(plan,text,spans)


def test_component_candidate_cannot_use_unrelated_copular_verb():
    from moac_vehicle import PlanError
    row=replace(candidate('motor','has_part','rotor'),source_span='motor é um instrumento.')
    with pytest.raises(PlanError,match='NO_REUSABLE_SOURCE_RELATIONS'):
        memory_plan('motor',(row,))


@pytest.mark.parametrize('predicate,description',[
    ('is_a','estrutura complexa de peças e materiais'),
    ('has_part','estrutura de peças e materiais'),
])
def test_moac_expansion_preserves_descriptions_but_spends_budget_on_concepts(predicate,description):
    from unittest.mock import Mock
    rows=(
        candidate('motor','is_a',description if predicate=='is_a' else 'instrumento'),
        candidate('motor','has_part',description if predicate=='has_part' else 'rotor'),
    )
    if predicate=='has_part':
        rows+=(candidate('motor','has_part','rotor'),)
    recall=Mock(side_effect=lambda name:(candidate('rotor','is_a','componente',source=2),)
                if name=='rotor' else ())
    plan,refs,urls,meta=expand_memory_plan('motor',rows,recall,
                                         max_lookups=1 if predicate=='is_a' else 2)
    text,spans=realize(plan)
    assert description in text
    assert any(r['object']==canonical(description) for r in refs)
    assert description not in [c.args[0] for c in recall.call_args_list]
    assert 'rotor' in [c.args[0] for c in recall.call_args_list]
    assert meta['descriptive_links_skipped']>=1 and meta['related_concepts']==1
    assert urls==['https://pt.wikipedia.org/?oldid=1','https://pt.wikipedia.org/?oldid=2']
    assert verify_realization(plan,text,spans) and not meta['identity_verified']


@pytest.mark.parametrize('number,bridge,target_verb',[
    ('singular','serve para','tem como função'),
    ('singular','tem a função de','tem como função'),
    ('plural','servem para','têm como função'),
    ('plural','têm a função de','têm como função'),
])
def test_function_frame_reuses_independent_evidence_in_existing_realizer(number,bridge,target_verb):
    from moac_constructions import learn_portuguese_plan
    from moac_semantic import source_candidates
    plural=number=='plural'
    def refs(name,verb,obj,revision):
        surface=name+'s' if plural else name
        rows,_=source_candidates([{'title':name,'extract':f'{surface} {verb} {obj}.',
            'url':f'https://pt.wikipedia.org/?oldid={revision}'}],'candidate:fixture')
        assert len(rows)==1
        return memory_plan(name,rows)
    plan,target_refs,_=refs('Bateria',target_verb,'armazenar energia',51)
    _,a,_=refs('Lâmpada',bridge,'iluminar ambientes',52)
    _,b,_=refs('Bomba',bridge,'transportar água',53)
    assert not learn_portuguese_plan(plan,target_refs,'fixture',training_refs=a)[0]
    learned,receipt=learn_portuguese_plan(plan,target_refs,'fixture',training_refs=a+b)
    assert learned=={(0,0):bridge}
    assert receipt['used'][0]['support']==2
    assert set(receipt['used'][0]['evidence'])=={a[0]['url'],b[0]['url']}
    text,spans=realize(plan,learned=learned)
    assert bridge in text and 'armazenar energia' in text
    assert verify_realization(plan,text,spans,learned=learned)
    assert not receipt['grammar_verified']


def test_function_construction_reuses_scoped_memory_in_portable_realization():
    from moac_focus import CognitiveFocus
    from moac_constructions import learn_portuguese_plan
    focus=CognitiveFocus()
    for subject,body,revision,scope in [
        ('Lâmpada','Lâmpada serve para iluminar ambientes.',61,'v2-chat'),
        ('Bomba','Bomba serve para transportar água.',62,'v2-chat'),
        ('Bateria','Bateria é um dispositivo. Bateria tem como função armazenar energia.',63,'v2-chat'),
        ('Torneira','Torneira serve para controlar água.',64,'other'),
    ]:
        focus.observe_task({'status':'SOURCES_FOUND','reply':body,'research_origin':'wikipedia_extracts',
            'sources':[{'title':subject,'extract':body,'url':f'https://pt.wikipedia.org/?oldid={revision}'}]},
            {'task_id':f'function-frame-{revision}','inflight':0,'inference_calls_used':0},
            chat_scope=scope)
    def recall(name):
        return focus.recall_candidates(name,'v2-chat',include_origin=True)
    plan,refs,_,_=expand_memory_plan('bateria',recall('bateria'),recall)
    training=[]
    for row in focus.public_construction_candidates('v2-chat'):
        _,examples,_=memory_plan(row.relation.subject,(row,))
        training.extend(examples)
    learned,receipt=learn_portuguese_plan(plan,refs,'v2-chat',training_refs=training)
    text,spans=realize(plan,learned=learned)
    assert 'Bateria serve para armazenar energia.' in text
    assert verify_realization(plan,text,spans,learned=learned)
    used=receipt['used']
    assert any(x['bridge']=='serve para' and x['support']==2 for x in used)
    assert all('64' not in ref for x in used for ref in x['evidence'])


def test_expansion_reference_is_bound_to_actual_selected_claim_not_just_object():
    rows=(candidate('motor','is_a','instrumento'),candidate('motor','has_part','bateria'))
    child=(candidate('bateria','is_a','componente',source=2),)+tuple(
        candidate('bateria','has_part',name,source=2)
        for name in ('polo','terminal','eletrodo','separador','eletrólito'))
    # Same relation object, but a different observed subject surface/number.
    # It is the seventh child claim, beyond the six-claim section limit.
    omitted=replace(candidate('bateria','has_part','polo',source=99),
                    subject_surface='baterias',source_span='baterias possuem polo.')
    child_plan,child_refs,_=memory_plan('bateria',child+(omitted,))
    assert len(child_refs)==7
    plan,refs,urls,meta=expand_memory_plan('motor',rows,
        lambda name: child+(omitted,) if name=='bateria' else (),max_depth=1)
    text,spans=realize(plan)
    assert meta['related_concepts']==1
    assert len(refs)==len(spans)==8
    assert all(r['url']!='https://pt.wikipedia.org/?oldid=99' for r in refs)
    assert urls==['https://pt.wikipedia.org/?oldid=1','https://pt.wikipedia.org/?oldid=2']
    assert 'baterias possuem' not in text.casefold()
    assert verify_realization(plan,text,spans)


@pytest.mark.parametrize("span",[
    "motor possui um rotor.",
    "motor é composto por um rotor.",
    "motor é constituído por um rotor.",
    "motor serve para mover objetos.",
    "motor tem como função mover objetos.",
])
def test_memory_realizer_does_not_relabel_legacy_relation_from_incompatible_verb(span):
    from moac_vehicle import PlanError
    row=replace(candidate("motor","is_a","um rotor"),source_span=span)
    with pytest.raises(PlanError,match="NO_REUSABLE_SOURCE_RELATIONS"):
        memory_plan("motor",(row,))


def test_memory_realizer_rejects_inconsistent_object_surface_without_mutating_source():
    from moac_vehicle import PlanError
    original=candidate("motor","has_part","um rotor")
    altered=replace(original,object_surface="uma bateria")
    with pytest.raises(PlanError,match="NO_REUSABLE_SOURCE_RELATIONS"):
        memory_plan("motor",(altered,))
    plan,refs,_=memory_plan("motor",(original,))
    assert plan.sections[0][1][0].object=="um rotor"
    assert refs[0]["object"]=="rotor"
    assert refs[0]["span"]==original.source_span


@pytest.mark.parametrize('predicate,claimed,span',[
    ('is_a','máquina','motor é um instrumento.'),
    ('has_part','rotor','motor possui um eixo.'),
    ('has_part','rotor','motor possui um eixo (rotor).'),
    ('has_function','armazenar energia','motor serve para produzir movimento.'),
    ('has_function','armazenar energia','motor serve para não armazenar energia.'),
    ('has_part','rotor','motor possui um eixo. outro motor possui rotor.'),
])
def test_c3_realizer_requires_object_supported_by_same_clause(predicate,claimed,span):
    from moac_vehicle import PlanError
    row=replace(candidate('motor',predicate,claimed),source_span=span)
    with pytest.raises(PlanError,match='NO_REUSABLE_SOURCE_RELATIONS'):
        memory_plan('motor',(row,))


@pytest.mark.parametrize('title,span,expected',[
    ('Motor','Motor é um tipo de máquina.',{'máquina'}),
    ('Motor','Motor é uma máquina que transforma energia.',{'máquina'}),
    ('Motor','Motor possui um rotor e um eixo.',{'rotor','eixo'}),
    ('Motor','Motor é composto por dois componentes: rotor e eixo.',{'rotor','eixo'}),
    ('Motor','Motor serve para produzir movimento.',{'produzir movimento'}),
])
def test_c3_same_clause_object_gate_preserves_acquired_relations(title,span,expected):
    from moac_semantic import source_candidates
    rows,_=source_candidates([{'title':title,'extract':span,
        'url':'https://pt.wikipedia.org/?oldid=81'}],'candidate:fixture')
    assert {r.relation.object for r in rows}==expected
    plan,refs,urls=memory_plan(title,rows)
    text,spans=realize(plan)
    assert {r['object'] for r in refs}==expected
    assert len(refs)==len(spans) and verify_realization(plan,text,spans)
    assert all(r['span']==span for r in refs)


def test_c3_compact_stream_skips_repeated_prefix_realization(monkeypatch):
    import json
    import moac_benchmark as bench
    rows=[
        {"s":"O motor","n":"s","p":"is","o":"uma máquina"},
        {"s":"O motor","n":"s","p":"part","o":"um rotor"},
        {"s":"O rotor","n":"s","p":"fn","o":"transmitir movimento"},
    ]
    original=bench.fit_plan
    calls=[]
    def tracked(plan,*args,**kwargs):
        calls.append(sum(len(cs) for _,cs in plan.sections))
        return original(plan,*args,**kwargs)
    monkeypatch.setattr(bench,"fit_plan",tracked)
    preview=bench.CompactPreview(800)
    emitted=preview.feed('{"r":['+json.dumps(rows[0])+',')
    assert emitted and calls==[1]
    # A complete JSON object without the next delimiter is not a new row.
    assert preview.feed(json.dumps(rows[1]))==""
    assert calls==[1]
    emitted+=preview.feed(','+json.dumps(rows[2])+']')
    assert preview.feed('}')==""
    assert calls==[1,3]
    final=bench.parse_compact(json.dumps({"r":rows}))
    expected,spans=realize(final,body_only=True)
    assert emitted==expected and preview.sections==3
    assert verify_realization(final,expected,spans,body_only=True)


def test_c3_compact_stream_repeated_prefix_still_checks_budget():
    import json
    from moac_benchmark import CompactPreview
    class Expired(RuntimeError):
        pass
    row={"s":"O motor","n":"s","p":"is","o":"uma máquina"}
    preview=CompactPreview(800)
    assert preview.feed('{"r":['+json.dumps(row)+',')
    def check():
        raise Expired()
    with pytest.raises(Expired):
        preview.feed(json.dumps(row),check)
    assert preview.sections==1


def test_c3_fit_plan_uses_one_realization_and_keeps_exact_prefixes(monkeypatch):
    import moac_benchmark as bench
    rows=[
        {"s":"O motor","n":"s","p":"is","o":"uma máquina"},
        {"s":"O motor","n":"s","p":"part","o":"um rotor"},
        {"s":"O motor","n":"s","p":"part","o":"um eixo"},
        {"s":"O rotor","n":"s","p":"fn","o":"transmitir movimento"},
        {"s":"O eixo","n":"s","p":"fn","o":"transmitir força"},
        {"s":"O eixo","n":"s","p":"needs","o":"um apoio"},
        {"s":"O apoio","n":"s","p":"is","o":"um componente"},
        {"s":"O apoio","n":"s","p":"fn","o":"sustentar o eixo"},
    ]
    plan=bench.rows_plan(rows)
    full,spans=realize(plan,body_only=True)
    calls=[]
    def tracked(*args,**kwargs):
        calls.append(1)
        return realize(*args,**kwargs)
    monkeypatch.setattr(bench,"realize",tracked)
    for boundary in range(1,len(full)+2):
        calls.clear()
        expected_count=sum(s["end"]<=boundary for s in spans)
        if not expected_count:
            with pytest.raises(bench.PlanError,match="BENCHMARK_FIRST_RELATION_TOO_LONG"):
                bench.fit_plan(plan,boundary)
        else:
            fitted,cut=bench.fit_plan(plan,boundary)
            body,actual=realize(fitted,body_only=True)
            assert body==full[:spans[expected_count-1]["end"]]
            assert len(actual)==expected_count
            assert cut==(expected_count<len(rows))
            assert verify_realization(fitted,body,actual,body_only=True)
        assert len(calls)==1


def test_c3_fit_plan_preserves_cooperative_cancellation():
    import moac_benchmark as bench
    plan=bench.rows_plan([
        {"s":"O motor","n":"s","p":"is","o":"uma máquina"},
        {"s":"O motor","n":"s","p":"part","o":"um rotor"}])
    calls=[]
    class Cancelled(RuntimeError):
        pass
    def check():
        calls.append(1)
        if len(calls)==3:raise Cancelled()
    with pytest.raises(Cancelled):
        bench.fit_plan(plan,800,check)



@pytest.mark.parametrize('bits',[4,6,8])
def test_quantized_plan_realizes_same_root_evidence(bits):
    from wave_functional_recall import contextual_plan
    topic='neurônio motor'; rows=root(topic,'axônio','terminal motor')
    plan,refs,urls=memory_plan(topic,rows)
    chosen,receipt=contextual_plan(plan,rows,topic,'O que é um neurônio motor?',PhasorFixture(),
        auxiliary=gate(),planner=memory_plan,clock=lambda:0.,quantized_bits=bits)
    assert receipt['status']=='REORDERED_ROOT_PRESENTATION'
    assert chosen.sections[1][1][0].object=='terminal motor'
    assert receipt['quantization']['exact_promotions']>=1
    assert not receipt['expansion_order_changed'] and not receipt['facts_verified']
    text,spans=realize(chosen)
    assert verify_realization(chosen,text,spans)
    assert 'terminal motor e axônio' in text
