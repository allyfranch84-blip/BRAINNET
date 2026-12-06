"""Bounded pragmatic planning over existing browser competencies.

Model output is a proposal, never command authority. No code, URL guessing,
autonomous replies, new actuator, or permission surviving a user command.
"""
import json
import time
from urllib.parse import urlsplit

OPS=('open_service','search','follow_result','write','send','read_reply')
def resume_request(text):
    return ' '.join(text.casefold().strip().rstrip('.!').split()) in ('execute o plano','continue o plano','continuar o plano')

def candidate_request(text):
    from situated_web_intent import normalized_words,observation_only,internal_browser_sequence,scoped_composition,contextual_composition,message_submission_intent,functional_field_request
    if not isinstance(text,str) or not 8<=len(text)<=800 or text.startswith('/') or observation_only(text):return False
    w=set(normalized_words(text))
    if w&{'nao','nunca','jamais','nem','externo','senha','password','token','apague','pague','compre'}:return False
    # Scope/goal gate, not an instruction grammar. The teacher resolves roles.
    if any(f(text) is not None for f in (internal_browser_sequence,scoped_composition,contextual_composition,message_submission_intent,functional_field_request)):return False
    return bool(w&{'navegador','tela','site','pagina','aba','chat','conversa','mensagem','resposta'}
        and w&{'abra','abrir','quero','querer','gostaria','acesse','pesquise','escreva','mande','envie','continuar'}
        and w&{'mensagem','mensagens','resposta','respota','conversa','chat','responde','responder','leia','ler'})

def proposal_prompt(text):
    return ('Interprete a intenção pragmática do usuário mesmo em português fragmentado, com erros, elipses ou sem conectivos. '
        'Decomponha em objetivos dependentes do navegador interno. Não execute nada. Retorne somente JSON compacto '
        '{"steps":[{"op":"open_service","value":"nome literal"},{"op":"write","value":"texto literal"},{"op":"send"},{"op":"read_reply"}]}. '
        'Operações: open_service (nome de serviço), search (consulta literal), follow_result (value: inteiro 1..10), '
        'write (texto que o usuário quer inserir), send (somente se enviar for desejado), read_reply. '
        'Cada valor textual deve ser um trecho literal da solicitação; não invente URLs nem mensagens. '
        'Abra o serviço antes de escrever; para busca+posição use search,follow_result. '
        'Não confunda escrever com enviar. Não gere resposta futura nem conversa ilimitada. '
        'Se não for um pedido de atuação web ou não puder decompor, retorne {"steps":[]}. '
        'O plano será mostrado ao usuário antes de qualquer efeito. Solicitação: '+json.dumps(text,ensure_ascii=False))

def parse_plan(raw,request):
    from situated_web_intent import valid_composed_query,normalized_words,ordinal_values
    from browser_composer_goal import valid_composition_text
    if not isinstance(raw,str) or len(raw)>1800:return None
    try:p=json.loads(raw)
    except (ValueError,TypeError):return None
    if not isinstance(p,dict) or set(p)!={'steps'} or not isinstance(p['steps'],list) or not 2<=len(p['steps'])<=5:return None
    steps=p['steps'];seen=[]
    for s in steps:
        if not isinstance(s,dict) or s.get('op') not in OPS:return None
        op=s['op'];v=s.get('value')
        if set(s)!=({'op','value'} if op in ('open_service','search','follow_result','write') else {'op'}):return None
        if op in seen:return None
        if op in ('open_service','search','write'):
            if not isinstance(v,str) or not v or len(v)>300 or v not in request or v!=v.strip():return None
            if op=='write':
                if not valid_composition_text(v):return None
            elif not valid_composed_query(v) or any(c in v for c in '/:@'):return None
        if op in ('open_service','search') and seen:return None
        if op=='follow_result' and (seen!=['search'] or type(v) is not int or v not in ordinal_values(normalized_words(request))):return None
        if op=='write' and (seen==['search']):return None
        if op=='send' and (not seen or seen[-1]!='write'):return None
        if op=='read_reply' and (not seen or seen[-1]!='send'):return None
        seen.append(op)
    return steps

def describe(steps):
    names={'open_service':'Localizar e abrir serviço','search':'Pesquisar','follow_result':'Abrir resultado na posição',
        'write':'Inserir no compositor','send':'Acionar envio uma vez','read_reply':'Observar resposta'}
    return '\n'.join(str(i)+'. '+names[s['op']]+(' — '+str(s['value']) if 'value' in s else '') for i,s in enumerate(steps,1))

def propose(bridge,text,budget):
    if budget is None:return None
    try:
        result=bridge._budgeted_conversation(proposal_prompt(text),return_result=True,structured_intent=True)
        steps=parse_plan(result.text,text)
    except Exception:steps=None
    if not steps:return {'status':'CLARIFICATION_REQUIRED','reply':'Reconheci uma possível tarefa composta no navegador, mas não confirmei a decomposição. Nenhuma ação executada.','logs':[],'dispatched':False}
    from situated_web_intent import situation
    context=situation(None,getattr(bridge,'_embedded_browser',None),getattr(bridge,'_browser_scope_hint',None)=='EXTERNAL_REQUESTED')
    if steps[0]['op'] not in ('open_service','search') and (not context or context.get('kind')!='NATIVE_TAB' or context.get('status')!='LOADED'):
        return {'status':'TARGET_REQUIRED','reply':'Interpretei a tarefa, mas não confirmei uma página carregada para a composição.','logs':[],'dispatched':False}
    bridge._browser_task_plan={'steps':steps,'index':0,'chat':getattr(bridge,'_active_workspace_chat',None),
        'expires':time.monotonic()+240,'phase':'PROPOSED','tab':None,'context':dict(context) if context and steps[0]['op'] not in ('open_service','search') else None,'receipts':[]}
    return {'status':'PLAN_PROPOSED','reply':'Interpretei seu objetivo e organizei as dependências:\n'+describe(steps)+
        '\nConfirme com “execute o plano”. Não vou gerar mensagens adicionais sem sua ordem.','logs':[],
        'dispatched':False,'task_plan':{'steps':steps,'phase':'PROPOSED','completed':0}}

def resume(bridge,context,budget):
    from browser_goal_planner import WebGoal
    from internal_browser import search_url
    from browser_goal_sequence import same_search
    from execution_authority import require_action_allowed
    p=getattr(bridge,'_browser_task_plan',None)
    def reply(status,message,**extra):
        return {'status':status,'reply':message,'logs':[],'dispatched':False,**extra}
    if not p or budget is None or p['chat']!=getattr(bridge,'_active_workspace_chat',None) or time.monotonic()>=p['expires']:
        bridge._browser_task_plan=None
        return reply('TARGET_REQUIRED','Não há plano válido nesta conversa.')
    require_action_allowed('BROWSER_NAVIGATE')
    def finish(status,message,**extra):
        info={'phase':p['phase'],'completed':p['index'],'total':len(p['steps']),'receipts':list(p['receipts'])}
        if status not in ('PLAN_WAITING','PLAN_PROPOSED'):bridge._browser_task_plan=None
        return reply(status,message,task_plan=info,**extra)
    if p['phase']=='NAVIGATION':
        seq=getattr(bridge,'_browser_goal_sequence',None)
        if not context or context.get('kind')!='NATIVE_TAB' or context.get('status')!='LOADED':
            return finish('PLAN_WAITING','Aguardando uma aba interna carregada. Continue o plano quando a página estiver pronta.')
        if seq is not p.get('sequence'):
            return finish('TARGET_CHANGED','A sequência de navegação mudou; não executei etapas dependentes.')
        if seq is not None:
            if seq.cancelled.is_set():return finish('CANCELLED','A navegação foi cancelada. Plano encerrado.')
            if seq.tab_id!=context['tab_id']:return finish('TARGET_CHANGED','A aba do plano mudou.')
            if not seq.destination_observed:
                if seq.stage in ('FAILED','EXPIRED','TARGET_UNCONFIRMED','DESTINATION_UNCONFIRMED','CONTEXT_CHANGED','MOTOR_UNCONFIRMED','INFERENCE_UNAVAILABLE'):
                    return finish('PARTIAL','Navegação não confirmada: '+seq.detail+' Restante não executado.')
                return finish('PLAN_WAITING','A navegação ainda está em investigação. Continue o plano após o carregamento.')
            if seq.stage in ('WAIT_COMPOSER_CONTEXT','COMPOSER') and (seq.composer is None or seq.composer.stage not in ('COMPOSER_FOCUSED','COMPOSER_UNCONFIRMED','COMPOSER_INTERRUPTED')):
                return finish('PLAN_WAITING','Aguardando a investigação da interface.')
            if not seq.destination or urlsplit(seq.destination).netloc!=urlsplit(context['url']).netloc:
                return finish('TARGET_CHANGED','O destino observado mudou.')
        else:
            tracker=getattr(bridge,'_browser_goal_tracker',None)
            if tracker is not p.get('tracker') or not same_search(context['url'],p['search_url']):
                return finish('PLAN_WAITING','A pesquisa solicitada ainda não foi confirmada.')
            receipt=tracker.summary() if tracker is not None else None
            if not receipt or receipt.get('status') not in ('DESTINATION_LOADED','SEARCH_LOADED'):
                return finish('PLAN_WAITING','Aguardando verificação da pesquisa.')
        p['index']+=p.pop('nav_count')
        p['receipts'].append({'op':'navigation','status':'DESTINATION_OBSERVED'})
        p['phase']='EXECUTING';p['context']=dict(context)
    while p['index']<len(p['steps']):
        budget.check_active()
        step=p['steps'][p['index']];op=step['op']
        if op in ('open_service','search'):
            url=search_url('google',step['value'])
            ordinal=None;count=1
            if op=='search' and p['index']+1<len(p['steps']) and p['steps'][p['index']+1]['op']=='follow_result':
                ordinal={'action':'follow_result','rank':p['steps'][p['index']+1]['value'],'rank_scope':'all'};count=2
            bridge._browser_scope_hint=None
            bridge._browser_goal_sequence=None
            r=bridge._contextual_site_navigation(url,goal=WebGoal(url,'discover' if op=='open_service' else 'search',step['value']),
                complete_discovery=op=='open_service',ordinal_intent=ordinal)
            if r.get('status') not in ('BROWSER_REQUESTED','TAB_REQUESTED','OBSERVED'):
                return finish('PARTIAL',r.get('reply','Navegação não confirmada.'))
            p.update(phase='NAVIGATION',sequence=getattr(bridge,'_browser_goal_sequence',None),
                tracker=getattr(bridge,'_browser_goal_tracker',None),search_url=url,nav_count=count)
            r['reply']+='\nPlano preservado. Quando a página estiver pronta, diga “continue o plano” para executar as etapas restantes.'
            r['task_plan']={'phase':'NAVIGATION','completed':p['index'],'total':len(p['steps'])}
            return r
        if not context or context.get('kind')!='NATIVE_TAB' or context.get('status')!='LOADED':
            return finish('TARGET_REQUIRED','Não há aba carregada para a etapa seguinte.')
        if p['context'] is not None and p['context']!=context:return finish('TARGET_CHANGED','A página mudou antes da etapa seguinte.')
        p['context']=dict(context)
        if op=='write':r=bridge._situated_web_request('no compositor de mensagem escreva: '+step['value'])
        elif op=='send':r=bridge._situated_web_request('envie a mensagem')
        elif op=='read_reply':
            r=None
            end=min(budget.deadline_monotonic,time.monotonic()+5)
            while time.monotonic()<end:
                budget.check_active()
                r=bridge._situated_web_request('qual foi a resposta?')
                if r and r.get('status')=='OBSERVED':break
                budget.cancellation_event.wait(.3)
        else:return finish('PARTIAL','Etapa sem pré-requisito confirmado.')
        r=r or {};status=r.get('status','UNCONFIRMED')
        accepted=(status=='EFFECT_VERIFIED' if op=='write' else
            r.get('submission_receipt',{}).get('dispatch_confirmed') is True if op=='send' else status=='OBSERVED')
        p['receipts'].append({'op':op,'status':status})
        if not accepted:return finish('PARTIAL','Etapa '+op+' não confirmada. '+r.get('reply','')+' Não repeti nem executei etapas dependentes.')
        p['index']+=1
        if op=='read_reply':
            return finish('OBSERVED','Plano executado até a observação da resposta:\n'+r['reply'])
    return finish('PLAN_COMPLETED','Etapas solicitadas executadas; consulte os recibos. Entrega não é presumida.')
