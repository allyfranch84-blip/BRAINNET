"""Opt-in FHRR ordering of existing public-source MOAC recall candidates.
No new candidates, identities, facts, persistence, actions or shared token cache.
"""
from collections import Counter
import json
from time import monotonic
import unicodedata
import numpy as np

_PREDICATES = frozenset(('has_part', 'has_function'))
_STOP = frozenset(('o','a','os','as','um','uma','de','do','da','dos','das','e','em',
                   'no','na','nos','nas','que','qual','quais','como','funciona','sobre',
                   'explique','significa','me','por','para','com','ser','é','são'))


def _words(text):
    if not isinstance(text,str) or len(text)>256:
        raise ValueError('TEXT_LIMIT')
    folded=''.join(c for c in unicodedata.normalize('NFKD',text.casefold())
                   if not unicodedata.combining(c))
    return set(''.join(c if c.isalnum() else ' ' for c in folded).split())-_STOP


def _rank(rows, topic, question, engine, clock, planner, attention=None, *, quantized_bits=None, quantization=None):
    started=clock()
    deadline=started+.025
    def guard():
        if clock()>=deadline:
            raise TimeoutError('WAVE_RECALL_SLICE')
    topic_words=_words(topic)
    extra=_words(question)-topic_words
    query=extra or topic_words
    if not 1<=len(query)<=6 or not 2<=engine.dim<=16384:
        return rows,'NO_CONTEXT',0
    if not 2<=len(rows)<=8:
        return rows,'CANDIDATE_LIMIT',0
    # Preserve the baseline's entire source/sense selection. Do not reorder
    # mixed sources, subjects, scope, model claims or negated proposals.
    first=rows[0]
    identity=(first.relation.scope,first.relation.subject,first.source_url,first.source_title)
    if (not all(identity) or identity[1]!=topic or not all(
            c.source=='PUBLIC_SOURCE_UNVERIFIED' and c.relation.negative is False
            and (c.relation.scope,c.relation.subject,c.source_url,c.source_title)==identity
            and isinstance(c.source_span,str) and bool(c.source_span.strip()) for c in rows)):
        return rows,'MIXED_EVIDENCE',0
    counts=Counter(c.relation.predicate for c in rows)
    if any(n>6 for n in counts.values()):
        return rows,'PLAN_CAPACITY',0
    if len({(c.relation.predicate,c.relation.object) for c in rows})!=len(rows):
        return rows,'DUPLICATE_RELATION',0
    if not any(a.relation.predicate==b.relation.predicate and a.relation.predicate in _PREDICATES
               for a,b in zip(rows,rows[1:])):
        return rows,'NO_GROUP',0
    cache={}
    dense=None
    if quantized_bits is not None:
        from qfhrr_core import DensePhaseQuantizer
        if type(quantized_bits) is not int or quantized_bits not in (4,6,8):
            raise ValueError('INVALID_RECALL_PRECISION')
        dense=DensePhaseQuantizer(engine.dim,quantized_bits)
    def term_vector(term):
        guard()
        v=np.asarray(engine.generate_vector('waves:w7a:term:'+term),dtype=np.complex64)
        if v.shape!=(engine.dim,) or not np.isfinite(v).all() or not np.allclose(np.abs(v),1.,atol=1e-4,rtol=0):
            raise ValueError('INVALID_PHASOR')
        return v
    def exact_vector(words):
        total=np.zeros(engine.dim,dtype=np.complex64)
        for term in sorted(words):
            guard()
            if dense is not None:
                # Exact checks regenerate only the terms of that comparison;
                # never retain a second full-precision term cache.
                total+=term_vector(term)
            else:
                if term not in cache:
                    if len(cache)>=24:
                        raise ValueError('TERM_LIMIT')
                    cache[term]=term_vector(term)
                total+=cache[term]
        if not words or not np.any(np.abs(total)>1e-8):
            raise ValueError('EMPTY_PHASE')
        return np.exp(1j*np.angle(total)).astype(np.complex64)
    def vector(words):
        if dense is None:
            return exact_vector(words),0.
        parts=[]
        for term in sorted(words):
            guard()
            if term not in cache:
                if len(cache)>=24:
                    raise ValueError('TERM_LIMIT')
                cache[term]=dense.pack(dense.quantize(term_vector(term)))
                if quantization is not None:
                    quantization['term_packets']=len(cache)
                    quantization['term_payload_bytes']=sum(map(len,cache.values()))
                    quantization['equivalent_complex_payload_bytes']=len(cache)*engine.dim*8
            parts.append(dense.unpack(cache[term]))
        guard()
        codes,error=dense.bundle_with_error_bound(parts)
        if quantization is not None:
            quantization['bundles']+=1
            quantization['max_bundle_error_bound']=max(quantization['max_bundle_error_bound'],error)
        return codes,error
    def similarity(a,b):
        if dense is None:
            return float(np.vdot(a[0],b[0]).real/engine.dim)
        if quantization is not None:quantization['quantized_scores']+=1
        return dense.similarity(a[0],b[0])
    exact_scores={}
    def exact_score(terms,query_terms):
        key=(frozenset(terms),frozenset(query_terms))
        if key not in exact_scores:
            guard()
            q_exact=exact_vector(query_terms)
            v_exact=exact_vector(terms)
            score=float(np.vdot(q_exact,v_exact).real/engine.dim)
            if not np.isfinite(score):raise ValueError('INVALID_EXACT_SCORE')
            exact_scores[key]=score
            if quantization is not None:quantization['exact_scores']+=1
        return exact_scores[key]
    def improves(a,b,*,cue=False):
        index=4 if cue else 2
        delta=b[index]-a[index]
        if dense is None:return delta>=.05
        # The chord bound allows inexpensive rejection of clearly inferior
        # pairs. Every proposed promotion (including ambiguous near-ties)
        # must still pass the original complex64 comparison.
        weight_factor=weight if cue else 1.
        error=(a[6]+b[6]+2*(cue_vector[1] if cue else q[1]))*abs(weight_factor)+.001
        if delta+error<.05:
            if quantization is not None:quantization['bounded_rejections']+=1
            return False
        terms=cue_words if cue else query
        verified_delta=weight_factor*(exact_score(b[5],terms)-exact_score(a[5],terms))
        guard()
        if quantization is not None:
            quantization['exact_pair_checks']+=1
            quantization['exact_promotions']+=int(verified_delta>=.05)
        return verified_delta>=.05
    q=vector(query)
    cue_words, weight = attention if attention is not None else (frozenset(), 0.)
    cue_vector=vector(cue_words) if cue_words else None
    output=list(rows); evaluated=0
    start=0
    while start<len(rows):
        pred=rows[start].relation.predicate
        end=start+1
        while end<len(rows) and rows[end].relation.predicate==pred:
            end+=1
        if pred in _PREDICATES and end-start>1:
            entries=[]
            for c in rows[start:end]:
                words=_words(c.object_surface)
                if extra:
                    words-=topic_words
                if not 1<=len(words)<=6:
                    return rows,'TERM_LIMIT',0
                overlap=len(query&words)
                v=vector(words)
                score=similarity(q,v)
                cue_overlap=len(cue_words&words)
                cue_score=weight*similarity(cue_vector,v) if cue_vector is not None else 0.
                if not np.isfinite(score) or not np.isfinite(cue_score):
                    raise ValueError('INVALID_SCORE')
                entries.append((c,overlap,score,cue_overlap,cue_score,frozenset(words),v[1]))
            # Stable, conservative adjacent promotion. The phase score must
            # improve AND exact cue coverage cannot decrease. No top-k pruning.
            for j in range(1,len(entries)):
                i=j
                while i>0:
                    a,b=entries[i-1],entries[i]
                    if cue_vector is None:
                        if b[1]==0 or b[1]<a[1] or not improves(a,b):
                            break
                    elif b[1]!=a[1] or b[3]<=a[3] or not improves(a,b,cue=True):
                        # Independent foreground may break lexical ties only.
                        break
                    entries[i-1],entries[i]=b,a
                    i-=1
            output[start:end]=[v[0] for v in entries]
            evaluated+=1
        start=end
    guard()
    changed=any(a is not b for a,b in zip(rows,output))
    if changed:
        if not callable(planner):
            return rows,'PLAN_CHECK_UNAVAILABLE',evaluated
        # Verify that the existing planner admits the same root evidence.
        # The order may change; source identity, excerpts and claim references may not.
        guard()
        _, original_refs, original_urls=planner(topic,rows)
        guard()
        _, proposed_refs, proposed_urls=planner(topic,tuple(output))
        guard()
        def evidence(refs):
            return sorted(json.dumps(ref,sort_keys=True,ensure_ascii=False,allow_nan=False) for ref in refs)
        if not original_refs or evidence(original_refs)!=evidence(proposed_refs) or original_urls!=proposed_urls:
            return rows,'PLAN_EVIDENCE_CHANGED',evaluated
    return tuple(output) if changed else rows,'REORDERED' if changed else 'UNCHANGED',evaluated


def _quantization_receipt(bits):
    return None if bits is None else {'bits':bits,'term_packets':0,'term_payload_bytes':0,
        'equivalent_complex_payload_bytes':0,'bundles':0,'max_bundle_error_bound':0.,
        'quantized_scores':0,'exact_scores':0,'exact_pair_checks':0,
        'exact_promotions':0,'bounded_rejections':0,'action_authorized':False}


def contextual_recall(rows, topic, question, engine, *, auxiliary, planner=None, clock=monotonic,
                      quantized_bits=None):
    """Run only after host scope/recall selection; return original tuple on failure."""
    started=clock()
    result=None
    quantization=_quantization_receipt(quantized_bits)
    if auxiliary is not None:
        try:
            result=auxiliary.session().run(_rank,rows,topic,question,engine,clock,planner,
                quantized_bits=quantized_bits,quantization=quantization)
        except Exception:
            pass
    selected,status,groups=result if result is not None else (rows,'BASELINE_FALLBACK',0)
    return selected,{'schema':'waves.functional_recall.v1','status':status,
        'candidates':len(rows),'groups':groups,'order_changed':status=='REORDERED',
        'elapsed_ms':max(0.,clock()-started)*1000,'facts_verified':False,
        'identity_verified':False,'action_authorized':False,
        **({'quantization':quantization} if quantization is not None else {})}


def contextual_plan(plan, rows, topic, question, engine, *, auxiliary, planner, clock=monotonic,
                    perceptual_cue=None, perceptual_reader=None, quantized_bits=None):
    """Reorder only the root presentation after conventional expansion.

    The expanded evidence, traversal and related sections are not rebuilt.
    The same cooperative gate covers scoring and the root-plan comparison.
    """
    from dataclasses import replace
    started=clock()
    quantization=_quantization_receipt(quantized_bits)
    # Optional attention may be unavailable before any cue was acquired.
    # Keep the already-enabled quantized recall route eligible in that
    # case. An acquired cue that later changes still invalidates the proposal.
    no_cue_fallback=(quantized_bits is not None and perceptual_reader is not None
                     and perceptual_cue is None)
    if no_cue_fallback:
        perceptual_reader=None

    def rank_and_apply():
        roots=[]
        def capture(name,candidates):
            result=planner(name,candidates)
            roots.append(result[0])
            return result
        attention=None
        if perceptual_reader is not None:
            from wave_perceptual_attention import attention_input
            attention=attention_input(perceptual_cue,perceptual_reader,question,clock=clock)
            if attention is None:
                return plan,'PERCEPTUAL_CONTEXT_UNAVAILABLE',0
        chosen,status,groups=_rank(rows,topic,question,engine,clock,capture,attention,
            quantized_bits=quantized_bits,quantization=quantization)
        if status!='REORDERED':
            return plan,status,groups
        if len(roots)!=2:
            return plan,'BASELINE_PLAN_MISMATCH',groups
        original,proposed=roots
        n=len(original.sections)
        # Actual expanded plan must contain the original root unchanged;
        # the alternative may reorder claims but not sections or membership.
        if (not n or type(plan) is not type(original) or type(plan) is not type(proposed)
                or plan.title!=original.title or proposed.title!=original.title
                or plan.sections[:n]!=original.sections or len(proposed.sections)!=n
                or any(h!=ph or Counter(cs)!=Counter(pcs)
                       for (h,cs),(ph,pcs) in zip(original.sections,proposed.sections))):
            return plan,'BASELINE_PLAN_MISMATCH',groups
        if clock()-started>=.025:
            return plan,'BASELINE_FALLBACK',groups
        if proposed.sections==original.sections:
            return plan,'UNCHANGED',groups
        if perceptual_reader is not None:
            current=attention_input(perceptual_cue,perceptual_reader,question,clock=clock)
            if current is None or current[0]!=attention[0] or clock()-started>=.025:
                return plan,'PERCEPTUAL_CONTEXT_CHANGED',groups
        return replace(plan,sections=proposed.sections+plan.sections[n:]),'REORDERED_ROOT_PRESENTATION',groups

    result=None
    if auxiliary is not None:
        try:
            result=auxiliary.session().run(rank_and_apply)
        except Exception:
            pass
    selected,status,groups=result if result is not None else (plan,'BASELINE_FALLBACK',0)
    return selected,{'schema':'waves.functional_recall.v2','status':status,
        'candidates':len(rows),'groups':groups,'order_changed':selected is not plan,
        'elapsed_ms':max(0.,clock()-started)*1000,'expansion_order_changed':False,
        'perceptual_attention':perceptual_reader is not None,
        **({'perceptual_status':'NO_CUE_QUANTIZED_FALLBACK'} if no_cue_fallback else {}),
        'semantic_identity_verified':False,
        'facts_verified':False,'identity_verified':False,'action_authorized':False,
        **({'quantization':quantization} if quantization is not None else {})}
