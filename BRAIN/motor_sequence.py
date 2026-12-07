"""Ordered execution of validated semantic plans, with explicit postconditions.

No model or native IO. GoalFrame is a proposal, not authority. Only the
existing adapter's receipt can confirm a step; dispatch alone is not an effect.
"""
from motor_intent import validate_plan
from abstract_understanding import GoalFrame

SPECIAL=frozenset(('open_app','move_to','click_target','inspect_monitor','inspect_context'))
READ_ONLY=frozenset(('inspect_monitor','inspect_context'))


def goal_frames(plan):
    """Project the existing validated motor vocabulary onto the shared goal type."""
    validate_plan(plan)
    if plan['status'] != 'execute':
        raise ValueError('nonexecutable plan')
    return tuple(
        GoalFrame('desktop', step['action'],
                  tuple((key, str(value)) for key, value in sorted(step.items()) if key != 'action'),
                  postconditions=('observation_received',) if step['action'] in READ_ONLY
                  else ('effect_verified',), origin='SEMANTIC_PROPOSAL')
        for step in plan['steps']
    )


def groups(steps):
    pending=[]
    for step in steps:
        if step['action']=='move':
            pending.append(step)
        else:
            # Preflight consecutive geometry together, observe after each other operation.
            if pending:
                yield pending
                pending=[]
            yield [step]
    if pending:
        yield pending


def execute_sequence(plan,run,*,check_active):
    frames=goal_frames(plan)
    receipts=[]
    completed=0
    total=len(frames)
    dispatched=False
    input_only=0
    any_effect=False
    failure=None
    for group in groups(plan['steps']):
        try:
            check_active()
        except Exception as exc:
            failure={'status':'CANCEL_REQUESTED','reply':str(exc),'dispatched':False}
            break
        try:
            result=run(group,tuple(receipts))
            if not isinstance(result,dict):
                raise TypeError('invalid receipt')
        except Exception as exc:
            # The adapter may already have acted. Never retry automatically.
            result={'status':'EFFECT_UNVERIFIED','reply':f'Etapa interrompida ({type(exc).__name__}).','dispatched':None}
        status=result.get('status','EFFECT_UNVERIFIED')
        expected=frames[completed:completed+len(group)]
        observed=(status=='OBSERVED' and all(frame.operation in READ_ONLY for frame in expected))
        verified=observed or (status=='EFFECT_VERIFIED' and all(frame.operation not in READ_ONLY for frame in expected))
        receipt={'start_step':completed+1,'steps':group,'status':status,'reply':result.get('reply',''),
                 'motor_results':result.get('motor_results',[]),'dispatched':result.get('dispatched'),
                 'expected':[list(frame.postconditions) for frame in expected],
                 'postconditions_verified':verified}
        receipts.append(receipt)
        if result.get('dispatched') is True:
            dispatched=True
        elif result.get('dispatched') is None and dispatched is False:
            dispatched=None
        if status=='INPUT_SENT':
            input_only+=len(group)
            if completed+len(group)<total:
                failure={'status':'GOAL_UNVERIFIED','reply':'Entrada enviada, mas efeito não confirmado; reobserve antes de planejar etapas dependentes.'}
            # Even at the last step, an input receipt does not establish completion.
            break
        if not verified:
            failure=result if status!='EFFECT_VERIFIED' and status!='OBSERVED' else {
                'status':'EFFECT_UNVERIFIED','reply':'Recibo incompatível com as pós-condições da etapa.'}
            break
        completed+=len(group)
        any_effect |= status=='EFFECT_VERIFIED'
    lines=[f'Sequência: {completed}/{total} etapas com pós-condições confirmadas pelo adaptador.']
    for item in receipts:
        first=item['start_step']
        last=first+len(item['steps'])-1
        label=str(first) if first==last else f'{first}-{last}'
        lines.append(f"{label}. [{item['status']}] {item['reply']}")
    if failure is not None:
        status='PARTIAL' if completed or dispatched is True or input_only else failure.get('status','EFFECT_UNVERIFIED')
        if not receipts or receipts[-1]['reply']!=failure.get('reply'):
            lines.append(str(failure.get('reply','')))
        lines.append('Sequência interrompida; etapas restantes não executadas.')
    else:
        status='INPUT_SENT' if input_only else 'EFFECT_VERIFIED' if any_effect else 'OBSERVED'
        if input_only:
            lines.append('Entrada enviada; efeito final não comprovado.')
    return {'status':status,'reply':'\n'.join(lines),'dispatched':dispatched,
            'completed_steps':completed,'total_steps':total,'input_only_steps':input_only,
            'sequence_results':receipts}


def reobserve_uncertain_effect(outcome, present, budget, *, clock=None):
    """Wait briefly for new, already sampled metadata, never repeat an action.

    Only acquisition starting after the attempt returned is eligible. A fresh
    sensor receipt is not a verified effect and cannot authorize continuation.
    """
    import math
    import time
    clock = time.monotonic if clock is None else clock
    rows = outcome.get('sequence_results') or ()
    last = rows[-1] if rows else outcome
    if (not isinstance(last, dict) or last.get('dispatched') is False
            or last.get('status') not in ('INPUT_SENT', 'EFFECT_UNVERIFIED', 'GOAL_UNVERIFIED')):
        return None
    result = {'status': 'UNAVAILABLE', 'channels': {}, 'effect_verified': False,
              'goal_verified': False, 'action_authorized': False,
              'requires_replan': True, 'replay_allowed': False}
    read = getattr(present, 'observation_receipt', None)
    if not callable(read) or budget is None:
        return result
    boundary = clock()
    end = min(boundary + .75, budget.deadline_monotonic)
    for _ in range(16):
        try:
            budget.check_active()
            if clock() >= end:
                break
            observation = read()
            budget.check_active()
        except Exception:
            return result
        if not isinstance(observation, dict):
            return result
        at = observation.get('at')
        channels = observation.get('channels')
        if (observation.get('schema') != 'brainnet.perceptual_present.receipt.v1'
                or observation.get('clock') != 'monotonic_session'
                or type(at) not in (int, float) or not math.isfinite(at)
                or not boundary <= at <= clock() or not isinstance(channels, dict)):
            return result
        fresh = {}
        for name in ('spatial', 'windows', 'uia'):
            sample = channels.get(name)
            if not isinstance(sample, dict) or sample.get('status') not in ('OBSERVED', 'PARTIAL'):
                continue
            start, stop, version = (sample.get(k) for k in ('started', 'ended', 'version'))
            if (type(start) in (int, float) and type(stop) in (int, float)
                    and math.isfinite(start) and math.isfinite(stop)
                    and boundary <= start <= stop <= at
                    and type(version) is int and version > 0):
                fresh[name] = {'status': sample['status'], 'version': version,
                               'started': start, 'ended': stop}
        if fresh:
            return {**result, 'status': 'FRESH_METADATA', 'channels': fresh}
        remaining = end - clock()
        if remaining <= 0 or budget.cancellation_event.wait(min(.05, remaining)):
            break
    return {**result, 'status': 'NO_FRESH_METADATA'}
