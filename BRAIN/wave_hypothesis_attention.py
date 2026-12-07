"""W7d.2: task-bound temporal attention over already admitted hypotheses.

Uses the existing ApplicationCue and task_scope. Foreground is relevant only
when the host explicitly establishes this for the active objective. No sensor,
memory, coordinator, persistence, new proposal, or production ranking change.
"""
from dataclasses import dataclass
from math import sqrt, isfinite
import numpy as np
from wave_scope import task_scope, valid_task, wave_origin
from wave_perceptual_attention import ApplicationCue, attention_input
from wave_functional_recall import _words


@dataclass(frozen=True)
class TemporalHypothesisContext:
    task_id: str
    scope: str
    concepts: tuple
    question: str
    cue: ApplicationCue
    reader: object
    authorize: object


def _context(ctx, scope, names, clock):
    if (type(ctx) is not TemporalHypothesisContext
            or not valid_task(ctx.task_id) or task_scope.get() != ctx.task_id
            or ctx.scope != scope or ctx.concepts != tuple(names)
            or type(ctx.cue) is not ApplicationCue or not callable(ctx.reader)
            or not callable(ctx.authorize) or not isinstance(ctx.question,str)
            or not 0 < len(ctx.question) <= 256):
        return None
    # This callback belongs to the existing host, not the sensor, LLM or
    # hypothesis. It must establish explicit goal relevance and live consent.
    if ctx.authorize(ctx.task_id,scope,tuple(names),ctx.question,ctx.cue.identity) is not True:
        return None
    result = attention_input(ctx.cue,ctx.reader,ctx.question,clock=clock)
    if result is None:
        return None
    words, weight = result
    independent = words - set().union(*(_words(n) for n in names))
    if not independent or not isfinite(weight) or not 0 < weight <= .5:
        return None
    return frozenset(independent), weight


def compare(ranked, *, context, scope, names, engine, guard, clock):
    """Called within the host's existing auxiliary slice; result is diagnostic.

    Frozen candidates and exact structural scores are shared by all variants.
    Static and decaying scalar overlap are compared with decaying FHRR.
    No ranking, source references, application names, task IDs or terms are
    exposed by this receipt. The default proposals stay unchanged.
    """
    guard()
    initial = _context(context,scope,names,clock)
    if initial is None:
        return {'status':'TIME_UNAVAILABLE'}
    if not 2 <= len(ranked) <= 16:
        return {'status':'CANDIDATE_LIMIT'}
    cue_words, _ = initial
    bags = []
    for _, _, matches in ranked:
        guard()
        words = frozenset().union(*(_words(n) for _,ln,rn,_,_ in matches for n in (ln,rn)))
        if len(words) > 12:
            return {'status':'TERM_LIMIT'}
        bags.append(words)
    scalar = [len(cue_words & bag)/sqrt(len(cue_words)*len(bag)) if bag else 0.
              for bag in bags]
    if not any(scalar):
        return {'status':'NO_EXACT_CUE_MATCH'}
    # Same eligibility mask for both methods; random phase interference
    # cannot promote an entirely unmatched neighbor.
    wave = None
    if engine is not None:
        if type(engine.dim) is not int or not 32 <= engine.dim <= 16384:
            return {'status':'DIMENSION_LIMIT'}
        terms = set(cue_words).union(*bags)
        if len(terms) > 32:
            return {'status':'TERM_LIMIT'}
        keys = {}
        with wave_origin('unknown'):
            for word in sorted(terms):
                guard()
                v=np.asarray(engine.generate_vector('waves:w7d:cue:'+word),dtype=np.complex64)
                if (v.shape!=(engine.dim,) or not np.isfinite(v).all()
                        or not np.allclose(np.abs(v),1.,atol=1e-4,rtol=0)):
                    return {'status':'INVALID_PHASOR'}
                keys[word]=v
        def unit(words):
            guard()
            total=np.sum([keys[w] for w in sorted(words)],axis=0)
            norm=float(np.linalg.norm(total))
            if not isfinite(norm) or norm<=1e-8:
                raise ValueError('DEGENERATE_BUNDLE')
            return total/norm
        cue_vector=unit(cue_words)
        wave=[float(np.clip(np.vdot(cue_vector,unit(bag)).real,0.,1.))
              if overlap>0 else 0. for bag,overlap in zip(bags,scalar)]
    # Re-read the live objective and foreground. Never reset the cue's
    # original acquisition time. Recompute the absolute decayed weight at
    # completion, rather than normalizing it away in the phase bundle.
    guard()
    final=_context(context,scope,names,clock)
    if final is None or final[0]!=cue_words:
        return {'status':'CONTEXT_CHANGED'}
    _, weight=final
    guard()
    base=[row[0] for row in ranked]
    def winner(bonus,w):
        return max(range(len(base)),key=lambda i:(base[i]+w*bonus[i],-i))
    static=winner(scalar,.5)
    decayed=winner(scalar,weight)
    fhrr=winner(wave,weight) if wave is not None else None
    return {'status':'SHADOW_COMPARED','candidates':len(base),'weight':weight,
            'static_top_changed':static!=0,'scalar_top_changed':decayed!=0,
            'decay_changes_static_top':static!=decayed,
            'fhrr_top_changed':None if fhrr is None else fhrr!=0,
            'fhrr_differs_from_scalar':None if fhrr is None else fhrr!=decayed,
            'fhrr_compared':fhrr is not None,'production_result_changed':False,
            'facts_verified':False,'identity_verified':False,'action_authorized':False}
