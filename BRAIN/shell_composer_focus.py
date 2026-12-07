"""Own-shell focus capability. Static script, no arbitrary DOM action or payload.

A generic functional focus goal is bound to the own process's current
foreground only, never to a prior external window or external page.
"""
import json
import os
from execution_authority import require_action_allowed
from perceptual_present import read_foreground_display

FOCUS_SCRIPT=r"""(()=>{
  const reply=status=>JSON.stringify({status});
  if(!document.hasFocus()||document.querySelector('[aria-modal="true"]'))return reply('CONTEXT_UNCONFIRMED');
  const candidates=Array.from(document.querySelectorAll('input[data-brainnet-composer="true"]')).filter(e=>{
    if(!e.isConnected||e.disabled||e.readOnly||e.closest('[hidden],[inert],[aria-hidden=true]'))return false;
    const r=e.getBoundingClientRect(),s=getComputedStyle(e);
    if(r.width<12||r.height<10||s.visibility!=='visible'||s.display==='none'||s.opacity==='0')return false;
    const x=(r.left+r.right)/2,y=(r.top+r.bottom)/2;
    if(x<0||y<0||x>=innerWidth||y>=innerHeight)return false;
    return document.elementFromPoint(x,y)===e;
  });
  if(candidates.length!==1)return reply('TARGET_UNCONFIRMED');
  const input=candidates[0];
  if(document.activeElement===input)return reply('ALREADY_FOCUSED');
  input.focus({preventScroll:true});
  return reply(document.hasFocus()&&document.activeElement===input?'FOCUS_OBSERVED':'FOCUS_UNCONFIRMED');
})()"""


def focus_own_composer(bridge,budget):
    """One focus request under the current human command; verify native context.

    No background grant; no physical cursor movement, text input or sending.
    None means own-shell target not established and caller must clarify.
    """
    if budget is None:return None
    window=getattr(bridge,'_window',None)
    if window is None or not callable(getattr(window,'evaluate_js',None)):return None
    before=read_foreground_display()
    if before is None or before['pid']!=os.getpid():return None
    budget.check_active()
    require_action_allowed('FOCUS_OWN_SHELL')
    if read_foreground_display()!=before:return None
    def reply(status,detail,**extra):
        return {'status':status,'reply':detail,'logs':[],'dispatched':False,
                'goal_verified':False,**extra}
    try:
        raw=window.evaluate_js(FOCUS_SCRIPT)
        result=json.loads(raw) if isinstance(raw,str) else raw
    except Exception:
        return reply('GOAL_UNVERIFIED','A solicitação de foco na interface própria não foi confirmada. Não repeti.')
    budget.check_active()
    require_action_allowed('FOCUS_OWN_SHELL')
    if read_foreground_display()!=before:
        return reply('TARGET_CHANGED','A janela em foco mudou durante a solicitação. Não confirmei o efeito.')
    if not isinstance(result,dict) or set(result)!={'status'} or result['status'] not in ('ALREADY_FOCUSED','FOCUS_OBSERVED'):
        return reply('TARGET_REQUIRED','Não confirmei um compositor único e visível na interface própria. Não usei outra janela.')
    already=result['status']=='ALREADY_FOCUSED'
    return reply('EFFECT_VERIFIED',('O compositor da própria BRAINNET já estava em foco.' if already else
        'Confirmei o foco no compositor da própria BRAINNET.')+' Não digitei, não enviei e não movi o mouse físico.',
        surface_observation={'surface':'OWN_SHELL','focus_verified':True,'already_focused':already,
                             'physical_input_dispatched':False,'text_inserted':False})
