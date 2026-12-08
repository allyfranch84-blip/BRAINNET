"""Single bounded consumer of K01's existing plan, not a second planner.

No generic command token, no model inference, no shell-triggered effects.
The shell only supplies the existing navigation receipt. One worker per bridge.
"""
import time
from threading import Lock, Thread
from execution_authority import issue_browser_result_grant, browser_result_scope
from browser_goal_planner import same_destination
from browser_goal_sequence import same_search
from wave_task_context import bind_wave_context

def progress(bridge, plan, grant, status, detail):
    previous=getattr(bridge,'_browser_task_progress',{})
    if (previous.get('task_id')==plan['task_id'] and previous.get('chat')==grant.chat
            and getattr(bridge,'_active_workspace_chat',None)==grant.chat):
        bridge._browser_task_progress={'task_id':plan['task_id'],'tab_id':grant.tab_id,
                                      'chat':grant.chat,'status':status,'detail':detail,
                                      **({'receipts':previous['receipts']} if 'receipts' in previous else {})}


def public_task_progress(bridge,key):
    """A tab is not a conversation identity; expose only its owned receipt."""
    row=getattr(bridge,'_browser_task_progress',None)
    if (not isinstance(row,dict) or 'chat' not in row
            or row['chat']!=getattr(bridge,'_active_workspace_chat',None)
            or row.get('tab_id')!=key):
        return None
    return {k:v for k,v in row.items() if k in ('task_id','status','detail','receipts')}

def launch(bridge,plan,result):
    tracker=plan.get('tracker')
    if tracker is None or getattr(bridge,'_browser_task_plan',None) is not plan:return
    tab=tracker.bound_tab()
    if not tab:return
    lock=vars(bridge).setdefault('_browser_task_worker_lock',Lock())
    if not lock.acquire(blocking=False):return
    grant=None
    try:
        step=plan['steps'][1]
        grant=issue_browser_result_grant(plan['task_id'],plan['chat'],tab,plan['search_url'],
                                         step['value'],step['rank_scope'])
        plan['grant']=grant
        if getattr(bridge,'_browser_task_plan',None) is not plan:
            grant.revoke();lock.release();return
        bridge._browser_task_progress={'task_id':plan['task_id'],'tab_id':tab,'chat':grant.chat,
            'status':'WAIT_SEARCH','detail':'Aguardando pesquisa carregada para selecionar o resultado autorizado.'}
        Thread(target=bind_wave_context(_run),args=(bridge,plan,grant,lock),name='browser-task-continuation',daemon=True).start()
        result['reply']=result['reply'].split('\nPlano preservado.')[0]+' Continuarei após confirmar a pesquisa; não repetirei um clique incerto.'
        result['task_plan']['continuation']='AUTOMATIC_SCOPED'
    except Exception:
        if grant is not None:grant.revoke()
        if plan.get('grant') is grant:plan.pop('grant',None)
        lock.release()
        # Existing supervised path remains; no new authority is issued here.

def _check(bridge,plan,grant):
    grant.check_active()
    if (getattr(bridge,'_browser_task_plan',None) is not plan
            or getattr(bridge,'_active_workspace_chat',None)!=grant.chat
            or getattr(bridge,'_browser_goal_tracker',None) is not plan.get('tracker')):
        raise PermissionError('BROWSER_TASK_CONTEXT_CHANGED')

def _run(bridge,plan,grant,lock):
    from browser_task_plan import resume
    from situated_web_intent import situation
    started=time.monotonic()
    status='PARTIAL';detail='Continuação não confirmada; nenhuma repetição automática.'
    try:
        while True:
            _check(bridge,plan,grant)
            receipt=plan['tracker'].summary()
            if receipt and receipt.get('status')!='PENDING':break
            grant.cancellation_event.wait(.15)
        if receipt.get('status') not in ('DESTINATION_LOADED','SEARCH_LOADED'):
            status=receipt.get('status','PARTIAL');detail='Pesquisa não confirmada; não cliquei.';return
        host=getattr(bridge,'_embedded_browser',None)
        context=situation(None,host,False)
        if (not context or context.get('tab_id')!=grant.tab_id
                or context.get('generation')!=receipt.get('generation')
                or context.get('url')!=receipt.get('url') or context.get('status')!='LOADED'
                or not same_search(context.get('url'),grant.search_url)):
            status='TARGET_CHANGED';detail='A aba ou documento mudou; não cliquei.';return
        _check(bridge,plan,grant)
        progress(bridge,plan,grant,'SELECTING','Pesquisa confirmada; verificando o resultado solicitado.')
        with browser_result_scope(grant):
            out=resume(bridge,context,grant,expected_plan=plan,task_grant=grant)
        status=out.get('status','PARTIAL')
        receipts=out.get('task_plan',{}).get('receipts',[])
        previous=getattr(bridge,'_browser_task_progress',{})
        if (previous.get('task_id')==plan['task_id'] and previous.get('chat')==grant.chat
                and getattr(bridge,'_active_workspace_chat',None)==grant.chat):
            # Status-only evidence; no search text, URL, page body or credentials.
            previous['receipts']=[{k:v for k,v in row.items() if k in
                ('op','status','effect_verified','destination_verified','native_dispatch_observed','stop_reason')} for row in receipts]
        last=receipts[-1] if receipts else {}
        if last.get('stop_reason')=='SPONSORED':
            status='CONFIRMATION_REQUIRED';detail='Publicidade sinalizada. Nenhum clique automático; escolha o link em uma nova instrução.'
        elif last.get('stop_reason')=='NEW_WINDOW':
            status='CONFIRMATION_REQUIRED';detail='O link abre outra janela. Nenhum clique automático; escolha-o em uma nova instrução.'
        else:
            detail=('Destino solicitado carregado e conferido.' if last.get('destination_verified')
                    else 'Continuação encerrada sem confirmação do destino; veja a página ou refaça o pedido.')
    except PermissionError:
        status='CANCELLED_OR_EXPIRED';detail='Tarefa revogada, expirada ou contexto perdido; efeito em andamento não presumido.'
    except Exception:
        status='PARTIAL';detail='Falha na continuação; nenhum clique será repetido.'
    finally:
        grant.revoke()
        if getattr(bridge,'_browser_task_plan',None) is plan:bridge._browser_task_plan=None
        try:
            progress(bridge,plan,grant,status,detail)
        finally:
            try:
                from temporal_evidence import publish_temporal
                # Diagnostic envelope, including the wait for the search receipt.
                # Completion is not a new proof of physical or semantic success.
                observed={'PLAN_COMPLETED':'COMPLETED','CANCELLED_OR_EXPIRED':'CANCELLED'}.get(status,'PARTIAL')
                publish_temporal(bridge._kernel,'host_action',observed,started,time.monotonic())
            except Exception:
                pass
            finally:
                lock.release()

def follow_verified_result(bridge,plan,context,step,grant):
    from browser_link_grounding import resolve_visible_link,click_observed_link
    def reply(status,detail,**extra):
        return {'status':status,'reply':detail,'destination_verified':False,**extra}
    _check(bridge,plan,grant)
    if (step.get('value')!=grant.rank or step.get('rank_scope')!=grant.rank_scope
            or context.get('tab_id')!=grant.tab_id or not same_search(context.get('url'),grant.search_url)):
        return reply('TARGET_CHANGED','Objetivo ou documento mudou.')
    host=getattr(bridge,'_embedded_browser',None)
    observed=resolve_visible_link(host,context,grant.rank,results_only=True,rank_scope=grant.rank_scope,budget=grant)
    if observed.get('status')!='OBSERVED':
        # Sponsored results require the existing separate manual confirmation route.
        # Do not create a new approval or silently choose another result.
        if observed.get('link_rejection')=='sponsored':
            progress(bridge,plan,grant,'CONFIRMATION_REQUIRED','Publicidade sinalizada; nenhum clique automático.')
            return reply('TARGET_REQUIRED','Publicidade sinalizada; escolha o resultado manualmente.',code='SPONSORED')
        return reply('TARGET_REQUIRED','Resultado não confirmado.')
    target=observed['target']
    if target.get('sponsored') or target.get('new_tab'):
        return reply('TARGET_REQUIRED','Publicidade ou nova janela requer supervisão.',code='SPONSORED' if target.get('sponsored') else 'NEW_WINDOW')
    _check(bridge,plan,grant)
    result=click_observed_link(host,context,target,budget=grant,task_grant=grant)
    if result.get('status') not in ('OBSERVED','BROWSER_REQUESTED') or not grant.click_dispatch_observed():
        return reply('PARTIAL','Despacho nativo do clique não confirmado; não repeti.',code='DISPATCH_UNCONFIRMED')
    # A motor acknowledgement or matching host is insufficient. Observe the
    # exact destination and a later generation in the same visible native tab.
    end=min(time.monotonic()+12,grant.deadline_monotonic)
    while time.monotonic()<end:
        _check(bridge,plan,grant)
        live=host.call('active_context')
        # A native read can return after revocation, chat switch or plan replacement.
        # Its historical result cannot certify the current task in that case.
        _check(bridge,plan,grant)
        if time.monotonic()>=end:
            return reply('PARTIAL','Prazo de observação do destino encerrado; não repeti.',code='DESTINATION_TIMEOUT',native_dispatch_observed=True)
        if not live.get('ok') or live.get('scope')!='INTERNAL_BROWSER' or live.get('tab_id')!=grant.tab_id:
            return reply('TARGET_CHANGED','Aba perdeu o contexto após o gesto.')
        generation=live.get('generation')
        if type(generation) is int and generation>context['generation'] and live.get('status')=='LOADED':
            if same_destination(live.get('url'),target['url']):
                return {'status':'OBSERVED','reply':'Destino exato carregado na aba autorizada.',
                        'destination_verified':True,'native_dispatch_observed':True}
            return reply('PARTIAL','Destino diferente do link observado; não repeti.')
        if type(generation) is not int or generation<context['generation']:
            return reply('TARGET_CHANGED','Geração do documento inválida.')
        grant.cancellation_event.wait(min(.15,max(0.,end-time.monotonic())))
    return reply('PARTIAL','Carregamento não confirmado; não repeti.',code='DESTINATION_TIMEOUT',native_dispatch_observed=True)
