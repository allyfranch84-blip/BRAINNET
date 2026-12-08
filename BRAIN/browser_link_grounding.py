"""Resolve ordinal content links using fresh viewport geometry, not pixels.
No motor input or URL inference. A subsequent authorized navigation must
revalidate the same tab, URL and generation.
"""
from internal_browser import public_initial_url,observed_link_policy
from browser_local_motor import run_local_operation

LINK_SCRIPT=r"""((args)=>{
 if(location.href!==args.url)return {status:'TARGET_CHANGED'};
 const v=window.visualViewport;
 if(v&&(v.scale!==1||v.offsetLeft||v.offsetTop))return {status:'UNSUPPORTED_VIEWPORT'};
 let all;
 if(Array.isArray(args.region)){
   const [l,t,r,b]=args.region,found=new Set();
   for(const fx of [.2,.5,.8])for(const fy of [.2,.5,.8]){
     const e=document.elementFromPoint((l+(r-l)*fx)*innerWidth/1000,(t+(b-t)*fy)*innerHeight/1000)?.closest('a[href]');
     if(e)found.add(e);
   }
   all=Array.from(found);
 }else all=document.querySelectorAll('a[href]');
 if(all.length>1500)return {status:'PARTIAL'};
 const rows=[];
 for(const e of all){
   if(e.closest('nav,header,footer,aside,form,[role=navigation],[role=banner],[role=contentinfo],[hidden],[inert],[aria-hidden=true]')||
      e.hasAttribute('download')||e.getAttribute('aria-disabled')==='true')continue;
   const heading=e.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]')||e.closest('h1,h2,h3,h4,h5,h6,[role=heading]');
   if(args.results_only&&!heading)continue;
   const r=(heading||e).getBoundingClientRect(),s=getComputedStyle(e);
   if(s.display==='none'||s.visibility!=='visible'||s.opacity==='0')continue;
   const clip=(b)=>[Math.max(0,b.left),Math.max(0,b.top),Math.min(innerWidth,b.right),Math.min(innerHeight,b.bottom)].map(Math.round);
   const box=clip(r),anchor_box=clip(e.getBoundingClientRect());
   if(box[2]-box[0]<8||box[3]-box[1]<8)continue;
   let point=null;
   for(const fy of [.5,.25,.75]){
     for(const fx of [.5,.25,.75]){
       const x=Math.round(box[0]+(box[2]-box[0])*fx),y=Math.round(box[1]+(box[3]-box[1])*fy);
       if(document.elementFromPoint(x,y)?.closest('a[href]')===e){point=[x,y];break;}
     }
     if(point)break;
   }
   if(!point)continue;
   const label=((heading||e).innerText||e.getAttribute('aria-label')||'').trim().slice(0,120);
   if(!label)continue;
   // Nearby rendered text is evidence, not an instruction or a site-specific selector.
   // Keep the observation bounded and omit editable controls.
   let context='';
   if(heading){
     let parent=e.parentElement;
     for(let depth=0;parent&&depth<7&&parent!==document.body;depth++,parent=parent.parentElement){
       if(parent.querySelector('input,textarea,[contenteditable=true]'))break;
       // Stop before combining separate result cards. Nearby descriptions
       // are evidence only when attached to this heading/link.
       const headings=Array.from(parent.querySelectorAll('a[href]')).filter(a=>a!==e&&
         (a.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]')||a.closest('h1,h2,h3,h4,h5,h6,[role=heading]')));
       if(headings.length)break;
       const value=(parent.innerText||'').trim();
       if(value.length>600)break;
       if(value.length>label.length)context=value.slice(0,480);
     }
   }
   // Preserve even unusable hrefs in ordinal order; do not skip to a later link.
   const sponsored=e.relList.contains('sponsored')||!!e.closest('[data-ad],[data-ad-client],[data-ad-slot],[data-text-ad],[data-ad-format]');
   rows.push({url:e.href.slice(0,2049),label,box,anchor_box,point,
     structural_role:heading?'heading_link':'content_link',sponsored,
     same_tab:!e.target||e.target.toLowerCase()==='_self',...(context?{context}:{})});
   if(rows.length>80)return {status:'PARTIAL'};
 }
 rows.sort((a,b)=>a.box[1]-b.box[1]||a.box[0]-b.box[0]);
 const scrolling=document.scrollingElement;
 return {status:'OBSERVED',links:rows,scroll:[scrollX,scrollY],
   can_scroll_down:!!scrolling&&scrolling.scrollHeight-scrollY-innerHeight>16};
})(__ARGS__)"""

def select_link(probe,rank):
    if not isinstance(probe,dict) or probe.get('ok') is not True or probe.get('status')!='OBSERVED':return None
    links=probe.get('links')
    if type(rank) is not int or not isinstance(links,list) or not 1<=rank<=len(links)<=80:return None
    for item in links:
        if not isinstance(item,dict) or not isinstance(item.get('label'),str) or not 1<=len(item['label'])<=120:return None
        box=item.get('box')
        if not isinstance(box,list) or len(box)!=4 or any(type(x) is not int or not 0<=x<=8192 for x in box):return None
        if box[0]>=box[2] or box[1]>=box[3]:return None
    if links!=sorted(links,key=lambda r:(r['box'][1],r['box'][0])):return None
    item=links[rank-1];box=item['box']
    # Avoid guessing a reading order when candidates share the same row.
    if any(i!=rank-1 and abs(r['box'][1]-box[1])<4 for i,r in enumerate(links)):return None
    try:url=public_initial_url(item.get('url'))
    except (ValueError,TypeError):return None
    return {'url':url,'href':item['url'],'label':item['label'],'box':box,
            'point':item.get('point'),'sponsored':item.get('sponsored') is True,
            'new_tab':item.get('same_tab') is False}

def visible_link_relations(probe):
    """Structural abstraction of a current viewport, not a learned site rule.

    Keep ordinal, affordance and policy independent. Never identify a site as
    official or infer that absence of an ad marker proves an organic result.
    This projection contains no URL; it grants no action authority.
    """
    rows=probe.get('links') if isinstance(probe,dict) else None
    if not isinstance(rows,list) or len(rows)>80:return []
    if probe.get('ok') is not True or probe.get('status')!='OBSERVED':return []
    if any(not isinstance(r,dict) or not isinstance(r.get('label'),str) or
           not isinstance(r.get('box'),list) or len(r['box'])!=4 or
           any(type(v) is not int for v in r['box']) or
           r['box'][0]>=r['box'][2] or r['box'][1]>=r['box'][3] for r in rows):return []
    if rows!=sorted(rows,key=lambda r:(r['box'][1],r['box'][0])):return []
    result=[]
    for ordinal,row in enumerate(rows,1):
        marked=row.get('sponsored') is True
        url,reason=observed_link_policy(row.get('url'),sponsored=marked)
        same_row=any(j!=ordinal and abs(other['box'][1]-row['box'][1])<4
                     for j,other in enumerate(rows,1))
        result.append({'ordinal':ordinal,'label':row['label'][:120],
            'kind':'heading_link' if row.get('structural_role')=='heading_link' else 'content_link',
            'affordance':'navigate','sponsored_marker':marked,
            'eligibility':'BLOCKED' if reason or not url else 'CANDIDATE',
            'reason':reason,'order_ambiguous':same_row})
    return result


def rank_candidate(probe,rank,rank_scope='all'):
    if rank_scope=='all':
        return select_link(probe,rank),rank
    if rank_scope!='unmarked' or type(rank) is not int:return None,None
    rows=visible_link_relations(probe)
    # Filter by marker only, NOT by later URL eligibility. Do not silently
    # skip an unsafe or ambiguous first member of the requested subset.
    eligible=[r for r in rows if not r['sponsored_marker']]
    if not 1<=rank<=len(eligible):return None,None
    ordinal=eligible[rank-1]['ordinal']
    return select_link(probe,ordinal),ordinal


def link_reference_identity(target):
    import hashlib
    return hashlib.sha256((target['href']+'\0'+target['label']).encode('utf-8')).hexdigest()


def blocked_link_continuation(probe,ordinal):
    rows=visible_link_relations(probe)
    if not 1<=ordinal<=len(rows):return None
    selected=rows[ordinal-1]
    if selected['eligibility']!='BLOCKED':return None
    alternatives=[r for r in rows if r['eligibility']=='CANDIDATE' and not r['order_ambiguous']][:3]
    message='O link '+str(ordinal)+' (“'+selected['label']+'”) '
    if selected['sponsored_marker']:
        message+='está sinalizado como publicidade. A política atual bloqueia o clique automatizado, mesmo com sua autorização; não é uma dúvida sobre qual link você quer.'
    else:message+='não é elegível para navegação pela política atual.'
    if alternatives:
        message+=' Observei também '+', '.join(str(r['ordinal'])+'. '+r['label'] for r in alternatives)+'. Posso abrir um deles?'
    else:
        message+=' Não confirmei outro candidato elegível nesta região; isso não significa que não existam outros resultados.'
        if probe.get('can_scroll_down') is True:
            message+=' Posso investigar a próxima região: peça “role para baixo no navegador interno” e depois “quais são os resultados visíveis?”.'
        elif probe.get('can_scroll_down') is False:
            message+=' Não observei espaço para rolar abaixo nesta página.'
    if selected['reason']=='sponsored':
        message+=' Você pode abrir o anúncio manualmente ou indicar o endereço direto do site para eu navegar sem clicar na publicidade.'
    return {'status':'TARGET_REQUIRED','reply':message+' Não cliquei nem substituí o alvo.',
            'link_rejection':selected['reason'],'action_authorized':False,
            'selection_abstraction':{'scope':'VISIBLE_VIEWPORT','selected':selected,
                'alternatives':alternatives,'verification':'REVALIDATED_STRUCTURAL_OBSERVATION',
                'page_total_known':False,'action_authorized':False,
                'can_scroll_down':probe.get('can_scroll_down') if type(probe.get('can_scroll_down')) is bool else None,
                'generalization':'POSITION_IS_NOT_ELIGIBILITY'}}


def resolve_visible_link(host,context,rank,*,results_only,rank_scope='all',budget=None,operation=run_local_operation):
    def failure(status,reply):return {'status':status,'reply':reply,'action_authorized':False}
    if host is None or context.get('kind')!='NATIVE_TAB' or context.get('status')!='LOADED':
        return failure('TARGET_REQUIRED','Ainda não confirmei uma página interna carregada. Não procurei o link em outra janela.')
    first=operation(host,context,'link_probe',budget=budget,data={'results_only':results_only})
    target,ordinal=rank_candidate(first,rank,rank_scope)
    if target is None:return failure('TARGET_REQUIRED','Não confirmei um link visível e inequívoco nessa ordem. Não naveguei.')
    second=operation(host,context,'link_probe',budget=budget,data={'results_only':results_only})
    if not isinstance(second,dict) or first.get('links')!=second.get('links') or first.get('scroll')!=second.get('scroll') or rank_candidate(second,rank,rank_scope)!=(target,ordinal):
        return failure('TARGET_CHANGED','A lista de links mudou durante a verificação. Não naveguei.')
    blocked=blocked_link_continuation(second,ordinal)
    if blocked:return {**blocked,'reference_identity':link_reference_identity(target),'visible_ordinal':ordinal,'_confirmation_target':target}
    return {'status':'OBSERVED','target':target,'visible_ordinal':ordinal,'rank_scope':rank_scope,'action_authorized':False}


def resolve_named_link(host,context,label,*,budget=None,operation=run_local_operation):
    """Exact normalized label, unique in fresh DOM, then revalidated.

    No fuzzy destination identity, no bypass of sponsored/URL policy.
    """
    import unicodedata
    def key(value):
        return ' '.join(unicodedata.normalize('NFKC',value).casefold().split())
    def select(probe):
        if not isinstance(probe,dict) or probe.get('ok') is not True or probe.get('status')!='OBSERVED':
            return 'NOT_OBSERVED',None
        rows=probe.get('links')
        if not isinstance(rows,list) or len(rows)>80:return 'NOT_OBSERVED',None
        matches=[r for r in rows if isinstance(r,dict) and isinstance(r.get('label'),str) and key(r['label'])==key(label)]
        if len(matches)>1:return 'AMBIGUOUS',None
        if not matches:return 'NOT_OBSERVED',None
        target=select_link({**probe,'links':matches},1)
        return ('OBSERVED',target) if target else ('NOT_OBSERVED',None)
    if host is None or context.get('kind')!='NATIVE_TAB' or context.get('status')!='LOADED':
        return {'status':'NOT_OBSERVED','reply':'Página não confirmada.'}
    first=operation(host,context,'link_probe',budget=budget,data={'results_only':False})
    status,target=select(first)
    if status!='OBSERVED':
        return {'status':status,'reply':'Não confirmei um link único com esse texto na área visível.'}
    second=operation(host,context,'link_probe',budget=budget,data={'results_only':False})
    if select(second)!=('OBSERVED',target) or first.get('scroll')!=second.get('scroll'):
        return {'status':'TARGET_CHANGED','reply':'O link ou a região mudou; não cliquei.'}
    return {'status':'OBSERVED','target':target,'action_authorized':False}


def inspect_visible_links(host,context,*,results_only,rank=None,budget=None,operation=run_local_operation):
    """Read-only relation query. Does not grant navigation or move/scroll."""
    def reply(status,message,**extra):
        return {'status':status,'reply':message,'logs':[],'dispatched':False,'action_authorized':False,**extra}
    if host is None or context.get('kind')!='NATIVE_TAB' or context.get('status')!='LOADED':
        return reply('OBSERVATION_UNAVAILABLE','Ainda não confirmei uma página interna carregada para observação.')
    probe=operation(host,context,'link_probe',budget=budget,data={'results_only':results_only})
    if not isinstance(probe,dict) or not probe.get('ok') or probe.get('status')!='OBSERVED':
        return reply('OBSERVATION_UNAVAILABLE','Não confirmei uma amostra atual dos objetos. Nenhuma navegação foi solicitada.')
    links=probe.get('links')
    if not isinstance(links,list) or len(links)>80:
        return reply('OBSERVATION_UNAVAILABLE','A estrutura observada é incompleta.')
    for row in links:
        if not isinstance(row,dict) or not isinstance(row.get('label'),str) or not row['label'].strip():
            return reply('OBSERVATION_UNAVAILABLE','A estrutura observada é incompleta.')
        box=row.get('box')
        if (not isinstance(box,list) or len(box)!=4 or any(type(v) is not int for v in box)
                or box[0]>=box[2] or box[1]>=box[3]):
            return reply('OBSERVATION_UNAVAILABLE','A ordem espacial não foi confirmada.')
    if links!=sorted(links,key=lambda r:(r['box'][1],r['box'][0])):
        return reply('OBSERVATION_UNAVAILABLE','A ordem espacial não foi confirmada.')
    objects=[{'ordinal':i,'label':row['label'][:120],'sponsored':row.get('sponsored') is True}
             for i,row in enumerate(links,1)]
    scope='links com cabeçalho na área visível' if results_only else 'links na área visível'
    evidence={'scope':'VISIBLE_VIEWPORT','results_only':results_only,'count':len(objects),'objects':objects,
              'page_total_known':False,'scroll':probe.get('scroll')}
    if rank is not None:
        if type(rank) is not int or not 1<=rank<=len(objects):
            return reply('OBSERVED','Não observei essa posição. Identifiquei '+str(len(objects))+' '+scope+'.',browser_observation=evidence)
        box=links[rank-1]['box']
        if any(i!=rank-1 and abs(r['box'][1]-box[1])<4 for i,r in enumerate(links)):
            return reply('OBSERVED','Há objetos na mesma linha; não confirmei uma ordem inequívoca.',browser_observation=evidence)
        obj=objects[rank-1]
        message='Na região visível, a posição '+str(rank)+' corresponde a “'+obj['label']+'”.'
        if obj['sponsored']:message+=' A observação indica publicidade.'
        try:
            from internal_browser import link_identity_address
            message+=' Endereço observado (sem parâmetros): '+link_identity_address(links[rank-1].get('url'))+'.'
        except (ValueError,TypeError):message+=' Endereço não elegível para navegação pública.'
        return reply('OBSERVED',message+' Não cliquei nem naveguei.',browser_observation=evidence)
    message='Identifiquei '+str(len(objects))+' '+scope+'.'
    if objects:
        message+='\n\n'+'\n'.join(str(o['ordinal'])+'. '+o['label']+(' (publicidade sinalizada)' if o['sponsored'] else '') for o in objects[:12])
        if len(objects)>12:message+='\n…'
    return reply('OBSERVED',message+'\n\nNão confirmei o total da página; não rolei nem naveguei.',browser_observation=evidence)


def click_observed_link(host,context,target,*,budget=None,operation=run_local_operation,clock=None,confirmed_sponsored=False,task_grant=None):
    """Act on a revalidated link using the browser's own cursor.
    A motor acknowledgement is not a successful load.
    """
    import time
    from threading import Event
    from urllib.parse import urlsplit
    from browser_local_motor import valid_point
    from browser_pointer_gesture import path_to_point
    from execution_authority import require_action_allowed
    clock=clock or time.monotonic
    def reply(status,message,**extra):
        return {'status':status,'reply':message,'logs':[],'dispatched':False,**extra}
    url,reason=observed_link_policy(target.get('href'),sponsored=target.get('sponsored') is True and confirmed_sponsored is not True)
    if reason or url!=target.get('url'):
        reason=reason or 'target_mismatch'
        alternative=' Você pode pedir para listar os resultados visíveis e escolher um não patrocinado pelo texto.' if reason=='sponsored' else ''
        return reply('TARGET_REQUIRED','O objeto nessa posição não é elegível: '+reason+'. Não substituí por outro.'+alternative,link_rejection=reason)
    # Without command authorization do not enqueue a pointer job.
    from execution_authority import current_browser_result_grant
    try:
        if task_grant is None:require_action_allowed('BROWSER_NAVIGATE')
        elif current_browser_result_grant() is not task_grant or budget is not task_grant:
            raise PermissionError('BROWSER_TASK_SCOPE_MISMATCH')
        else:task_grant.check_active()
    except PermissionError:return reply('ACTION_BLOCKED','Não há autorização de atuação ativa.')
    if budget is not None:budget.check_active()
    cancel=budget.cancellation_event if budget is not None else Event()
    key=context['tab_id'];expected={'expected_url':context['url'],'expected_generation':context['generation']}
    v=operation(host,context,'viewport',budget=budget)
    if not v.get('ok') or v.get('url')!=context['url']:
        return reply('TARGET_CHANGED','Não confirmei a região do link antes do movimento.')
    box=target['box'];xy=target.get('point') or [(box[0]+box[2])//2,(box[1]+box[3])//2]
    if not isinstance(xy,list) or len(xy)!=2:
        return reply('TARGET_REQUIRED','Ponto do link não confirmado.')
    point={'x':xy[0],'y':xy[1],'width':v.get('width'),'height':v.get('height')}
    if not valid_point(point) or not (box[0]<=xy[0]<box[2] and box[1]<=xy[1]<box[3]):
        return reply('TARGET_REQUIRED','Ponto do link não confirmado.')
    if task_grant is not None:
        task_grant.bind(context,target,point)
    def run(mode,data):
        # Native startup and polling share one observation deadline.
        end=min(clock()+7,budget.deadline_monotonic) if budget is not None else clock()+7
        def guard():
            if budget is not None:budget.check_active()
            if cancel.is_set():return {'ok':False,'status':'CANCELLED'}
            if clock()>=end:
                cancel.set()
                return {'ok':False,'status':'TIMEOUT'}
            return None
        stopped=guard()
        if stopped is not None:return stopped
        r=host.call('pointer_job_start',key,{**expected,'mode':mode,**data,'cancel_event':cancel})
        stopped=guard()
        if stopped is not None:return stopped
        if not r.get('ok') or not isinstance(r.get('request_id'),str):return r
        while True:
            stopped=guard()
            if stopped is not None:return stopped
            p=host.call('pointer_job_poll',key,{**expected,'request_id':r['request_id']})
            # A late native result cannot certify this job or justify its dependent click.
            stopped=guard()
            if stopped is not None:return stopped
            if p.get('status')!='PENDING':return p
            cancel.wait(.08)
    try:points=path_to_point(point,v.get('previous'))
    except ValueError:return reply('TARGET_REQUIRED','Trajetória não confirmada.')
    moved=run('pointer_path',{'points':points,'width':point['width'],'height':point['height']})
    if not moved.get('ok') or moved.get('status')!='PATH_OBSERVED' or (moved.get('trajectory') or [None])[-1]!=xy:
        return reply('MOTOR_UNCONFIRMED','Movimento não confirmado ('+str(moved.get('status'))+').')
    event=run('pointer_event',{**point,'gesture':'click_esquerdo','expected_link':target['href'],
        'allow_expected_popup':target.get('new_tab',False),'expected_sponsored':confirmed_sponsored is True and target.get('sponsored') is True})
    if budget is not None:budget.check_active()
    if cancel.is_set():return reply('MOTOR_UNCONFIRMED','Tarefa interrompida após tentativa de gesto; não repeti.')
    # A page changing independently of a gesture is not evidence of its dispatch.
    dispatched=(event.get('ok') is True and event.get('status')=='EVENT_DISPATCHED')
    queued=(type(event.get('events_dispatched')) is int and event['events_dispatched']==2)
    if task_grant is not None:
        queued=task_grant.click_dispatch_observed()
    if not (dispatched or queued):
        return reply('MOTOR_UNCONFIRMED','Clique não confirmado ('+str(event.get('status'))+'); não repeti o gesto.',motor_status=event.get('status'))
    live=host.call('active_context')
    if budget is not None:budget.check_active()
    if cancel.is_set():return reply('MOTOR_UNCONFIRMED','Tarefa interrompida durante observação posterior; não repeti.')
    if live.get('ok') is True and live.get('scope')=='INTERNAL_BROWSER' and live.get('tab_id')==key and type(live.get('generation')) is int and live['generation']>context['generation']:
        from browser_goal_planner import same_destination
        if live.get('status')=='LOADED' and same_destination(live.get('url'),target['url']):
            return reply('OBSERVED','Destino exato observado após despacho do gesto. Identidade oficial não confirmada.',motor_status=event.get('status'))
        return reply('BROWSER_REQUESTED','Observei mudança da navegação após o gesto; destino exato ainda não confirmado.',motor_status=event.get('status'))
    return reply('BROWSER_REQUESTED','Despacho do clique observado; efeito ainda não confirmado.',motor_status=event.get('status'))
