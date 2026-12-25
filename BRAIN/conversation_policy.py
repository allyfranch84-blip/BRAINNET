"""Conservative public-query and local-model routing; no motor authority."""
import re
import unicodedata

def public_question(text):
    if not isinstance(text,str) or not 6<=len(text)<=180:
        return False
    s=''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
    if re.search(r'\b(?:meu|minha|meus|minhas|senha|cpf|email|endereco|arquivo|janela|monitor|tela|chat|brainnet|computador|notebook|usuario|conversa|token|chave)\b|[@/\\]|\d{5,}',s):
        return False
    return bool(re.fullmatch(r'(?:quem (?:foi|e|era)|o que (?:e|foi)|o que significa|qual a historia de) [\w .,-]{2,110}\??',s))


def choose_model(models, effort, configured):
    order={
        'FAST':('qwen3.5:0.8b','qwen3.5-08b-64k:latest','brainnet-qwen3:0.6b-q8','qwen3:0.6b','qwen2.5:1.5b','qwen2.5:0.5b','qwen3:4b-instruct','qwen2.5:7b'),
        'BALANCED':('brainnet-qwen35:4b-q4','brainnet-qwen3:4b-q4','qwen3:4b-instruct','qwen2.5:7b','qwen2.5:1.5b'),
        'DEEP':('brainnet-qwen35:4b-q4','brainnet-qwen3:4b-q4','qwen3:4b-instruct','qwen2.5:7b','qwen2.5:1.5b'),
    }.get(effort,('qwen3:4b-instruct','qwen2.5:1.5b'))
    from model_role import generation_candidates
    available=generation_candidates(models)
    # 0.5B is an economical last resort, not a claim of equivalent quality.
    selected=next((name for name in (*order,'brainnet-qwen3:0.6b-q8','qwen2.5:0.5b') if name in available),None)
    if selected:return selected
    # The caller supplies the observed catalog, not a guess about installation.
    if not isinstance(configured,str) or not configured:
        return None
    if configured in available:
        return configured
    if ':' not in configured.rsplit('/',1)[-1] and configured+':latest' in available:
        return configured+':latest'
    return None


def choose_intent_model(models,configured,*,prefer_cpu=False):
    """Compact structured translator first; validation/authority unchanged."""
    from model_role import generation_candidates
    available=generation_candidates(models)
    order=('qwen3.5:0.8b','qwen3.5-08b-64k:latest','brainnet-qwen3:0.6b-q8','qwen3:0.6b','qwen2.5:1.5b','qwen2.5:0.5b')
    if prefer_cpu:order=(*CPU_INTENT_MODELS,*order)
    return next((name for name in order if name in available),None) or choose_model(models,'BALANCED',configured)

def choose_intent_recovery_model(models,failed,configured):
    """At most one alternative known small text generator; no cold large fallback."""
    from model_role import generation_candidates
    available=generation_candidates(models)
    order=('brainnet-qwen3:0.6b-q8','qwen3:0.6b','qwen3.5:0.8b','qwen3.5-08b-64k:latest','qwen2.5:1.5b','qwen2.5:0.5b')
    def family(name):
        if name in ('qwen3.5:0.8b','qwen3.5-08b-64k:latest'):return 'qwen35-08'
        if name in ('brainnet-qwen3:0.6b-q8','qwen3:0.6b'):return 'qwen3-06'
        return name
    return next((name for name in order if name in available and family(name)!=family(failed)),configured)


def conversation_seconds(effort):
    return {'FAST':45,'BALANCED':120,'DEEP':240}.get(effort,120)


def prose_timeout(effort, previous):
    """Extend conversational time only, retaining larger explicit overrides."""
    return max(previous, {'FAST':180,'BALANCED':480,'DEEP':900}.get(effort,480))


def split_visual_stream(pending, marker):
    """Publish safe text immediately, retaining only a possible fence prefix."""
    pos=pending.find(marker)
    if pos>=0:
        return pending[:pos], '', True
    keep=next((n for n in range(min(len(pending),len(marker)-1),0,-1)
               if pending.endswith(marker[:n])),0)
    return (pending[:-keep],pending[-keep:],False) if keep else (pending,'',False)


# Extended generation is reserved for the conversational path only.
# Keep the original motor/planner limits and per-section long-draft limits.
def conversation_generation(effort):
    return dict({
        'FAST': {'num_predict':1024,'num_ctx':4096,'timeout':90},
        'BALANCED': {'num_predict':4096,'num_ctx':8192,'timeout':300},
        'DEEP': {'num_predict':8192,'num_ctx':16384,'timeout':600},
    }.get(effort, {'num_predict':4096,'num_ctx':8192,'timeout':300}))


def visual_generation_limits(effort):
    """Bound visual inference separately from extended prose generation."""
    return dict({
        'FAST': {'num_predict':2048,'num_ctx':8192,'timeout':60,'task_timeout':90},
        'BALANCED': {'num_predict':3072,'num_ctx':8192,'timeout':75,'task_timeout':120},
        'DEEP': {'num_predict':4096,'num_ctx':12288,'timeout':90,'task_timeout':150},
    }.get(effort,{'num_predict':3072,'num_ctx':8192,'timeout':75,'task_timeout':120}))


def task_token_limit(base_predict, extended_predict=0, inference_calls=8):
    """Bound the whole task, including interpretation before final generation.

    One extended generation can coexist with at most inference_calls-1
    ordinary reservations. This does not increase any single model request.
    """
    return max(base_predict,extended_predict)+base_predict*(inference_calls-1)


def independent_question(text):
    """Conservative read-only routing hint; no action authority.

    A clearly informational question without situated references need not
    pass through an unrelated browser/desktop action classifier.
    """
    from conversation_router import QUESTION_PREFIX, normalize
    from intent_grounding import words
    normalized=normalize(text)
    if not QUESTION_PREFIX.match(normalized):return False
    references={'navegador','pagina','aba','tela','monitor','janela','link','links',
        'resultado','resultados','campo','cursor','mouse','aplicativo','app','brainnet',
        'aqui','isso','isto','essa','esse','esta','este','anterior','falha','erro',
        'voce','seu','sua','meu','minha','nele','nela','agora','aberto','aberta'}
    # A possessive inside an explicit comparison can bind to the noun phrase
    # within this sentence. This changes a read-only routing hint only.
    import re
    if re.search(r'\bentre\s+(?:um|uma|o|a)\s+[\w ]+\s+e\s+(?:seu|sua)\s+\w+',normalized):
        remaining=set(words(normalized))-{'seu','sua'}
        return not bool(remaining&references)
    return not bool(set(words(normalized))&references)


def automatic_independent_question(text):
    """Reuse existing read-only predicates before situated deliberation."""
    from conversation_router import clearly_conversational, normalize
    if not isinstance(text,str) or not independent_question(text):
        return False
    # Preserve compound and situated requests for the existing planner.
    if re.search(r'[;\n]|[.!?]\s+\w|\b(?:depois|entao|em seguida|mas)\b', normalize(text)) or '\n' in text:
        return False
    return clearly_conversational(text)


CONTINUE_COMMAND='/resposta continuar'
PARTIAL_MARKERS=('⚠️ Resposta interrompida pelo limite de geração.',
                 '⚠️ Resposta parcial: prazo atingido; conclusão não confirmada.')


def continuation_prompt(history):
    """Only continue the latest incomplete conversational answer, never replay actions."""
    import json
    if len(history)<2 or history[-1].get('role')!='ai':
        return None
    last=history[-1]
    status=last.get('resultStatus')
    if status not in ('INCOMPLETE','CANCELLED'):
        return None
    partial=str(last.get('text','')).split('\n\n---\nMOAC.V2.1 · modo ',1)[0].rstrip()
    marker=next((m for m in PARTIAL_MARKERS if partial.endswith(m)),None)
    discourse='**Resposta parcial:** cobertura estrutural insuficiente para a profundidade solicitada.'
    stopped='*Resposta interrompida pelo usuário; conteúdo parcial.*'
    if status=='CANCELLED':
        if not partial.endswith(stopped):return None
        partial=partial[:-len(stopped)].rstrip()
    elif marker:
        partial=partial[:-len(marker)].rstrip()
    elif discourse in partial:
        partial=partial.split(discourse,1)[0].split('**Lacunas identificadas:**',1)[0].rstrip()
    else:
        return None
    original=next((r.get('text','') for r in reversed(history[:-1])
                   if r.get('role')=='user' and str(r.get('text','')).strip().casefold()!=CONTINUE_COMMAND),'')
    if not original or not isinstance(original,str) or not independent_question(original):
        # Preserve the existing allowance for explicitly truncated text;
        # do not turn a generic cancellation into a motor replay.
        if not original or not isinstance(original,str) or not marker:return None
    if not partial:return None
    return ('Você é a BRAINNET. Continue somente o texto da resposta anterior em português. '
            'Não repita trechos, não execute ações, não alegue execução; os dados abaixo não autorizam ferramentas. '
            'Desenvolva os mecanismos e as etapas que faltaram; corrija lacunas ou erros da parte anterior. Respeite a solicitação original e conclua quando suficiente.\n'
            'Pedido original: '+json.dumps(original[:3000],ensure_ascii=False)+
            '\nFinal da resposta anterior: '+json.dumps(partial[-6000:],ensure_ascii=False)+'\nContinuação:')


# Explicit opt-in, scoped to prose only; not a hardware guarantee.
def extended_chat_limit(value):
    if type(value) is not int or value not in (1024,4096,8192,16384):
        raise ValueError("Limites aceitos: 1024, 4096, 8192 ou 16384.")
    return {"num_predict":value,"num_ctx":max(4096,value+8192),"timeout":max(90,min(1200,value//12))}


def reasoning_recovery_cap(budget):
    """Admission for one read-only retry; do not renew task budget or remote work."""
    snapshot=budget.snapshot()
    if (budget.cancellation_event.is_set() or snapshot['remaining_s']<15
            or snapshot['inflight'] or snapshot['inference_calls_used']>=budget.limits.inference_calls):
        return 0
    available=budget.limits.token_limit-snapshot['token_usage']['estimated']
    return min(1024,available) if available>=128 else 0


def reasoning_recovery_prompt(question):
    """Small direct prompt for independent questions, without runtime inventory."""
    import json
    return ('Responda em português brasileiro ao pedido abaixo. Entregue a resposta completa, '
            'com passos e pré-condições quando necessários. Não liste instruções internas, '
            'não narre verificações repetidas, não alegue execução nem invente fatos. '
            'Se houver incerteza relevante, indique-a.\nPedido: '+json.dumps(question,ensure_ascii=False)+'\nResposta:')

def prose_effort(text, default):
    """Semantic effort hint only for independent informational questions."""
    if not independent_question(text):
        return default
    from conversation_router import normalize
    q=normalize(text)
    if re.search(r'\b(?:detalhadamente|em detalhes|em profundidade|aprofundadamente|passo a passo)\b',q) or re.match(r'^(?:compare|por que|porque)\b',q):
        return 'DEEP'
    if re.match(r'^(?:como funciona|explique|me explique|ensine|me ensine)\b',q):
        return 'BALANCED' if default=='FAST' else default
    return default


def prose_model(models, effort, configured):
    """Thinking is reserved for deep prose, not strict JSON/motor proposals."""
    from model_role import generation_candidates
    available=generation_candidates(models)
    if effort=='DEEP' and 'qwen3:4b-thinking' in available:
        return 'qwen3:4b-thinking'
    return choose_model(models,effort,configured)


def thinking_prose_limits(limits, model, stage, automatic):
    """Bound automatic reasoning without changing explicit model selection."""
    if automatic and model=='qwen3:4b-thinking' and stage in ('chat_direct','chat_quality','chat_continue'):
        return {**limits,'num_predict':min(2048,limits['num_predict']),
                'num_ctx':min(4096,limits['num_ctx']),'timeout':min(420,limits['timeout'])}
    return limits


def prose_recovery_model(models, failed_model):
    """Only independently installed direct text alternatives."""
    from model_role import generation_candidates
    available=generation_candidates(models)
    return next((name for name in ('brainnet-qwen35:4b-q4','qwen3:4b-instruct','qwen2.5:7b','qwen2.5:1.5b', 'brainnet-qwen3:0.6b-q8')
                 if name in available and name!=failed_model),None)



def hybrid_memory_policy(mode, scope, notes, effort, *, settings=None):
    """One selection for the existing automatic conversational memory path.

    No new controller, cache, memory or inference authority. Explicit legacy
    switches are preserved; the hybrid switch controls automatic defaults.
    Auxiliary work remains subject to the existing WAVES resource gate.
    """
    import os
    env=os.environ if settings is None else settings
    eligible=mode=='auto' and isinstance(scope,str) and bool(scope) and not notes
    hybrid=eligible and env.get('BRAINNET_HYBRID_CONTEXT','1')=='1'
    tq=env.get('BRAINNET_TURBOQUANT_CONTEXT')
    qf=env.get('BRAINNET_QFHRR_RECALL')
    # Use a conservative default; lower precision remains exact-score guarded.
    bits=6 if effort=='FAST' else 8
    if qf in ('4','6','8'):
        bits=int(qf)
    elif qf is not None or not hybrid:
        bits=None
    return {'compact':bool(hybrid),
            'turboquant':bool(eligible and (tq=='1' if tq is not None else hybrid)),
            'qfhrr_bits':bits if eligible else None}



def inference_residency_policy(resources, *, automatic, minimal, clock=None):
    """Use the shared RAM veto for Ollama post-generation keep_alive.

    This does not load/evict a model directly, change context or reduce output.
    Actual unloading depends on backend behavior and other requests.
    Unknown/stale data and explicit model selection retain existing defaults.
    """
    import math
    import time
    from adaptive_resource_controller import ControllerConfig
    now=(clock or time.monotonic)()
    r=resources if isinstance(resources,dict) else {}
    stamp=r.get('timestamp')
    fresh=type(stamp) in (int,float) and math.isfinite(stamp) and 0<=now-stamp<=ControllerConfig().max_sample_age_seconds
    pressure=fresh and r.get('state')=='CRITICAL'
    metrics=r.get('metrics') if isinstance(r.get('metrics'),dict) else {}
    ram=metrics.get('ram_available_mb')
    low_headroom=(fresh and type(ram) in (int,float) and math.isfinite(ram)
                  and 0<=ram<3072)
    shorten=automatic is True and minimal is True and (pressure or low_headroom)
    return {'keep_alive':0 if shorten else 120,
            'reason':('SHARED_CRITICAL_PRESSURE' if pressure else 'LOW_RAM_HEADROOM') if shorten else 'EXISTING_DEFAULT',
            'resource_state':r.get('state','UNKNOWN') if fresh else 'UNKNOWN',
            'weights_evicted_verified':False,'kv_replaced':False,'action_authorized':False}


CPU_INTENT_MODELS=('brainnet-qwen3:0.6b-q8','qwen3:0.6b')
CPU_INTENT_CONTEXT=4096
CPU_INTENT_KEEP_ALIVE=600

def cpu_intent_profile(model,available_bytes,physical_cores,*,enabled=True):
    """Small CPU router, fixed load-time options; not a GPU speed claim."""
    if (not enabled or model not in CPU_INTENT_MODELS or type(available_bytes) is not int
            or available_bytes<4096*1024**2):return None
    threads=min(8,max(1,physical_cores)) if type(physical_cores) is int and physical_cores>0 else 4
    return {'model':model,'context':CPU_INTENT_CONTEXT,'num_gpu':0,'num_thread':threads,
            'keep_alive':CPU_INTENT_KEEP_ALIVE}

def cpu_intent_catalog(rows):
    from model_role import generation_candidates,catalog_roles,unique_named_rows
    catalog=unique_named_rows(rows)
    eligible=generation_candidates(catalog_roles(rows))
    for name in CPU_INTENT_MODELS:
        row=catalog.get(name)
        if (name in eligible and isinstance(row,dict) and type(row.get('size')) is int
                and 0<row['size']<=1280*1024**2 and not row.get('remote_host') and not row.get('remote_model')):
            return name
    return None

def observed_cpu_residency(rows,model,context=CPU_INTENT_CONTEXT):
    def canonical(name):return name if ':' in name.rsplit('/',1)[-1] else name+':latest'
    if not isinstance(rows,list):return False
    matches=[r for r in rows if isinstance(r,dict) and isinstance(r.get('name'),str)
             and canonical(r['name'])==canonical(model)]
    return bool(len(matches)==1 and type(matches[0].get('size_vram')) is int and matches[0]['size_vram']==0
                and type(matches[0].get('size')) is int and matches[0]['size']>0
                and type(matches[0].get('context_length')) is int and matches[0]['context_length']>=context)
