"""Task-local inspectable decision summaries, not a hidden reasoning transcript."""
from contextvars import ContextVar
from copy import deepcopy

_active=ContextVar('brainnet_cognitive_trace',default=None)
MAX_EVENTS=96
PURPOSES={
    'intent':'Interpretar efeito e alvo da solicitação, sem executar.',
    'intent_route':'Selecionar capacidade pelo objetivo semântico; validar o alvo antes de observar ou agir.',
    'intent_recovery':'Reinterpretar uma resposta inválida uma única vez, somente para objetivo informativo.',
    'research_plan':'Identificar assunto e planejar investigação.',
    'research_explain':'Organizar proposições com evidências das fontes.',
    'research_audit':'Revisar suporte semântico das proposições.',
    'public_study':'Extrair conhecimento candidato de fonte pública.',
    'ac01_extract':'Extrair relações conceituais da evidência original.',
    'cog01_extract':'Identificar objetivos, restrições e evidências do trecho.',
    'cog01_synthesis':'Organizar os registros extraídos em uma síntese.',
    'chat_discourse':'Planejar explicação discursiva.',
    'chat_plan':'Propor estrutura de explicação.',
    'plan':'Propor estrutura relacional.',
    'editor_project':'Planejar arquivos e dependências do projeto.',
    'editor_file':'Produzir conteúdo de arquivo conforme plano.',
    'visual':'Propor representação visual estruturada.',
    'chat_direct':'Gerar resposta conversacional direta.',
    'chat_continue':'Desenvolver a parte restante da explicação anterior sem executar ações.',
    'chat_quality':'Gerar resposta conversacional de recuperação.',
    'chat_recovery':'Tentar resposta textual independente após término sem resposta útil, no orçamento original.',
    'baseline':'Gerar resposta de referência.',
    'chat_benchmark_plan':'Planejar resposta experimental.',
    'chat_benchmark_direct':'Gerar referência neural experimental.',
    'native_plan':'LLM decompõe o pedido em capacidades nativas, com evidência literal por etapa.',
    'native_plan_recovery':'Uma nova tentativa de plano completo, sem repetir entradas.',
    'temporal_feedback':'Avaliar o recibo visual observado e propor a próxima observação ou parada, sem autorizar entrada.',
    'situated_intent':'Interpretar objetivo no ambiente observado.',
    'scoped_button_plan':'LLM seleciona sequência compacta de controles reais da janela explicitamente nomeada; cada etapa será reobservada.',
    'scoped_button_recovery':'LLM alternativo corrige proposta rejeitada com os mesmos rótulos vivos, sem entrada adicional.',
}

def purpose(stage,structured=False,visual=False):
    key=stage or ('visual' if visual else 'intent' if structured else 'chat_direct')
    return key,PURPOSES.get(key,'Inferência sem finalidade específica registrada.')

def begin(task_id):
    trace={'task_id':task_id,'events':[],'dropped':0}
    return trace,_active.set(trace)

def end(token):
    _active.reset(token)

def record(event):
    trace=_active.get()
    append(trace,event)

def append(trace,event):
    if trace is None or not isinstance(event,dict) or event.get('task_id')!=trace['task_id']:return
    # Retain only bounded operational fields and explicit decision summaries.
    # Never copy prompts, raw model output, native thought or browser contents.
    row={}
    for key in ('kind','state','source','summary','stage','model','backend','error_type','result_status','native_thinking'):
        value=event.get(key)
        if isinstance(value,str):row[key]=value[:400]
    for key in ('timestamp','duration_ms','output_tokens','native_thinking_chars'):
        value=event.get(key)
        if type(value) in (int,float):row[key]=value
    # Retain explicit token receipts only; no inference from text length.
    for key in ('input_tokens','output_tokens'):
        value=event.get(key)
        if type(value) is int and value>=0:row[key]=value
        else:row.pop(key,None)
    if len(trace['events'])>=MAX_EVENTS:
        # Keep the opening decision and latest observations.
        trace['events'].pop(1);trace['dropped']+=1
    trace['events'].append(row)

def snapshot(trace):
    return deepcopy({'schema':'OC.1','task_id':trace['task_id'],
                     'events':trace['events'],'dropped':trace['dropped']})

def archive_projection(value, task_id):
    """Bounded presentation metadata; never a source of action authority."""
    if (not isinstance(task_id,str) or len(task_id)!=32 or
            any(c not in '0123456789abcdef' for c in task_id) or
            not isinstance(value,dict) or value.get('schema')!='OC.1' or
            value.get('task_id')!=task_id or not isinstance(value.get('events'),list)):
        return None
    trace={'task_id':task_id,'events':[],'dropped':0}
    for event in value['events'][-MAX_EVENTS:]:
        if isinstance(event,dict):
            append(trace,{**event,'task_id':task_id})
    return snapshot(trace) if trace['events'] else None
