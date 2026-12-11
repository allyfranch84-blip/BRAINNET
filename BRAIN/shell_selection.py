"""Exact selection of observed options of registered own-shell controls.
Read-only DOM probe, then existing typed settings operation with readback.
Never dispatch an arbitrary click, JS payload, external input, or new authority.
"""
import json
import os
from execution_authority import require_action_allowed
from perceptual_present import read_foreground_display

OBSERVE_SCRIPT=r"""(()=>{
  if(!document.hasFocus()||document.querySelector('[aria-modal="true"]'))return JSON.stringify([]);
  const visible=e=>{
    if(!e.isConnected||e.closest('[hidden],[inert],[aria-hidden=true]'))return false;
    const r=e.getBoundingClientRect(),s=getComputedStyle(e),x=(r.left+r.right)/2,y=(r.top+r.bottom)/2;
    return r.width>=12&&r.height>=10&&s.visibility==='visible'&&s.display!=='none'&&s.opacity!=='0'
      &&x>=0&&y>=0&&x<innerWidth&&y<innerHeight&&document.elementFromPoint(x,y)===e;
  };
  return JSON.stringify(Array.from(document.querySelectorAll('select[data-brainnet-selector]')).filter(visible).slice(0,16)
    .map(e=>({id:e.dataset.brainnetSelector,value:e.value,disabled:e.disabled,
      options:Array.from(e.options).slice(0,16).filter(o=>!o.disabled&&!(o.parentElement?.disabled)).map(o=>({value:o.value,label:o.textContent.trim()}))})));
})()"""

# Capability registration is per controller contract, not per label or request.
REGISTRY={'effort-mode':('get_effort_mode','set_effort_mode',frozenset(('AUTO','FAST','BALANCED','DEEP')))}

def normalized(s):
    return ' '.join(s.casefold().split()) if isinstance(s,str) else ''

def candidate(rows,label):
    if not isinstance(rows,list) or len(rows)>16:return None
    found=[]
    for row in rows:
        if not isinstance(row,dict) or row.get('id') not in REGISTRY or not isinstance(row.get('options'),list) or len(row['options'])>16:continue
        ident=row['id'];get,setter,values=REGISTRY[ident]
        if sum(isinstance(x,dict) and x.get('id')==ident for x in rows)!=1:continue
        if row.get('value') not in values or type(row.get('disabled')) is not bool:continue
        for option in row['options']:
            if isinstance(option,dict) and option.get('value') in values and normalized(option.get('label'))==normalized(label):
                found.append((ident,row['value'],option['value'],row['disabled']))
    return found[0] if len(found)==1 else None

def select_observed_option(bridge,text,budget):
    from situated_web_intent import explicit_click_reference,effect_evidence
    label=explicit_click_reference(text)
    if not label or not effect_evidence(text,'interact_control') or budget is None:return None
    from perception_route import report
    def stage(status,message):report(bridge,budget,'OWN_DOM_SELECTOR',status,message)
    stage('PROCESSING','Inspecionando opções dos seletores registrados da própria interface.')
    w=getattr(bridge,'_window',None)
    if w is None or not callable(getattr(w,'evaluate_js',None)):
        stage('INCOMPLETE','A própria janela ou a inspeção DOM está indisponível.')
        return None
    before=read_foreground_display()
    if not before or before['pid']!=os.getpid():
        stage('INCOMPLETE','A janela em foco não foi confirmada como a própria BRAINNET.')
        return None
    def observe():
        raw=w.evaluate_js(OBSERVE_SCRIPT)
        return candidate(json.loads(raw) if isinstance(raw,str) else raw,label)
    attempted=False
    def reply(status,message,**kw):
        return {'status':status,'reply':message,'logs':[],'dispatched':attempted,'goal_verified':False,**kw}
    try:
        budget.check_active()
        match=observe()
        if match is None:
            stage('INCOMPLETE','Nenhuma opção única e visível correspondente foi confirmada no DOM.')
            return None
        stage('OBSERVED','Opção registrada e única observada no DOM; verificando controlador.')
        ident,old,desired,disabled=match
        getter,setter,_=REGISTRY[ident]
        read=getattr(bridge,getter,None);write=getattr(bridge,setter,None)
        if not callable(read) or not callable(write):return reply('TARGET_REQUIRED','O seletor foi observado, mas seu controlador não está disponível.')
        state=read()
        if not isinstance(state,dict) or state.get('ok') is not True or state.get('mode')!=old or read_foreground_display()!=before:
            return reply('TARGET_CHANGED','O estado do seletor ou o contexto mudou. Não alterei a preferência.')
        def receipt(status,verified):
            return {'control':ident,'selected':desired,'status':status,'state_verified':verified,
                    'physical_click':False,'gui_render_verified':False}
        if desired==old:
            return reply('OBSERVED','A opção “'+label+'” já está selecionada; confirmei também o estado do controlador. Não cliquei nem alterei a preferência.',
                         own_selection=receipt('ALREADY_SELECTED',True))
        # Explicit user selection is a request for the typed preference effect,
        # not a click on a disabled DOM element. The existing setting applies
        # to subsequent tasks; the active task keeps its original budget/mode.
        budget.check_active()
        require_action_allowed('SELECT_OWN_REGISTERED_OPTION')
        if observe()!=match or read_foreground_display()!=before:
            return reply('TARGET_CHANGED','O seletor mudou antes da solicitação. Não alterei a preferência.')
        attempted=True
        effect=write(desired)
        budget.check_active()
        after=read()
        if (not isinstance(effect,dict) or effect.get('ok') is not True or not isinstance(after,dict)
                or after.get('ok') is not True or after.get('mode')!=desired):
            return reply('GOAL_UNVERIFIED','Solicitei a seleção pelo controlador, mas não confirmei o estado. Não repeti.',
                         own_selection=receipt('UNVERIFIED',False))
        return reply('EFFECT_VERIFIED','Selecionei “'+label+'” pelo controlador da própria interface; o estado '+desired+
                     ' foi confirmado para as próximas tarefas. Não simulei clique nem movi o mouse.',
                     own_selection=receipt('STATE_VERIFIED',True))
    except PermissionError:raise
    except Exception as exc:
        stage('INCOMPLETE','Falha ao verificar seletor: '+type(exc).__name__+'.')
        return reply('GOAL_UNVERIFIED','Não confirmei a operação do seletor próprio. Não repeti.')
