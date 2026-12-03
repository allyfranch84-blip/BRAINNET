"""Bounded, event-driven site discovery under an explicit navigation request.

The shell's regular status poll advances a narrow, session-only plan. No
general command authority is retained: at most one extra HTTPS navigation
to a freshly observed, matching result. No model output, input or login.
"""
from threading import RLock, Event
from urllib.parse import urlsplit,parse_qs
import time
from internal_browser import public_initial_url
from browser_goal_planner import same_destination
from browser_local_motor import run_local_operation
from situated_web_intent import normalized_words

def same_search(observed,expected):
    """Accept added search parameters only on the registered search origin."""
    if same_destination(observed,expected):return True
    try:
        actual=urlsplit(public_initial_url(observed));wanted=urlsplit(public_initial_url(expected))
        return (wanted.hostname=='www.google.com' and wanted.path=='/search'
                and actual.hostname in ('www.google.com','google.com','www.google.com.br','google.com.br')
                and actual.path=='/search' and not actual.fragment
                and parse_qs(actual.query).get('q')==parse_qs(wanted.query).get('q')
                and len(parse_qs(actual.query).get('q',[]))==1)
    except (ValueError,TypeError):return False

def matching_result(probe,target):
    if not isinstance(probe,dict) or probe.get('ok') is not True or probe.get('status')!='OBSERVED':return None
    rows=probe.get('links')
    if not isinstance(rows,list) or not 1<=len(rows)<=80:return None
    wanted=normalized_words(target)
    if not wanted:return None
    found={}
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('label'),str):continue
        try:url=public_initial_url(row.get('url'))
        except ValueError:continue
        p=urlsplit(url)
        # A search title and a matching host component are corroboration,
        # not authentication. Reject search redirects and query-bearing links.
        if p.query or p.fragment:continue
        label=normalized_words(row['label'])
        host=p.hostname.casefold().split('.')
        if not any(label[i:i+len(wanted)]==wanted for i in range(len(label))):continue
        if ''.join(wanted) not in [x.replace('-','') for x in host[:-1]]:continue
        found[url]={'url':url,'label':row['label'][:120]}
    return next(iter(found.values())) if len(found)==1 else None

class BrowserGoalSequence:
    def __init__(self,goal,*,tab_id=None,previous_generation=None,clock=time.monotonic):
        if goal.kind!='discover' or not goal.target_label:raise ValueError('discovery required')
        self.goal=goal;self.tab_id=tab_id;self.previous_generation=previous_generation
        self.clock=clock;self.deadline=clock()+45;self.lock=RLock();self.cancelled=Event()
        self.stage='WAIT_SEARCH';self.destination=None;self.generation=None
        self.attempts=0;self.detail='Aguardando observação da pesquisa.'
    def cancel(self):
        self.cancelled.set()
    def summary(self):
        return {'stage': 'CANCELLED' if self.cancelled.is_set() else self.stage,
                'detail':'Sequência cancelada.' if self.cancelled.is_set() else self.detail,
                'goal_verified':False,'official_identity_verified':False}
    def observe(self,action,key,state,host,*,requested_url=None,operation=run_local_operation):
        if not self.lock.acquire(blocking=False):return self.summary()
        try:
            if self.cancelled.is_set():return self.summary()
            if self.stage not in ('WAIT_SEARCH','WAIT_DESTINATION'):return self.summary()
            if self.clock()>=self.deadline:
                self.stage='EXPIRED';self.detail='Prazo da sequência encerrado.';return self.summary()
            if self.tab_id is None:
                if action!='show' or not same_destination(requested_url,self.goal.url) or not state.get('ok'):return None
                self.tab_id=key
            if key!=self.tab_id:return None
            if action in ('hide','close'):
                self.cancel();return self.summary()
            if not state.get('ok') or not state.get('visible'):return None
            if state.get('status') in ('NAVIGATION_FAILED','BLOCKED','UNAVAILABLE'):
                self.stage='FAILED';self.detail='Carregamento falhou.';return self.summary()
            if state.get('status')!='LOADED':return self.summary()
            generation=state.get('generation')
            if type(generation) is not int:return None
            if self.stage=='WAIT_DESTINATION':
                if generation<=self.generation:return self.summary()
                if same_destination(state.get('url'),self.destination):
                    self.stage='CANDIDATE_LOADED';self.detail='Destino candidato carregado; identidade oficial não confirmada.'
                else:
                    self.stage='DESTINATION_UNCONFIRMED';self.detail='Destino final diferente do endereço observado.'
                return self.summary()
            if self.previous_generation is not None and generation<=self.previous_generation:return self.summary()
            if not same_search(state.get('url'),self.goal.url):
                self.stage='CONTEXT_CHANGED';self.detail='A pesquisa foi substituída.';return self.summary()
            ctx=host.call('active_context')
            if (not ctx.get('ok') or ctx.get('scope')!='INTERNAL_BROWSER' or ctx.get('tab_id')!=key
                    or ctx.get('generation')!=generation or ctx.get('status')!='LOADED'
                    or not same_search(ctx.get('url'),self.goal.url)):
                self.stage='CONTEXT_CHANGED';self.detail='Aba ativa não corresponde à pesquisa.';return self.summary()
            self.attempts+=1
            first=operation(host,ctx,'link_probe',data={'results_only':True})
            target=matching_result(first,self.goal.target_label)
            if target is None:
                if self.attempts>=3:
                    self.stage='TARGET_UNCONFIRMED';self.detail='Não encontrei destino único por título e domínio.'
                else:self.detail='Investigando resultados visíveis.'
                return self.summary()
            if self.cancelled.is_set() or self.clock()>=self.deadline:return self.summary()
            second=operation(host,ctx,'link_probe',data={'results_only':True})
            if (not isinstance(second,dict) or first.get('links')!=second.get('links') or first.get('scroll')!=second.get('scroll')
                    or matching_result(second,self.goal.target_label)!=target):
                self.stage='CONTEXT_CHANGED';self.detail='Os resultados mudaram durante a observação.';return self.summary()
            if self.cancelled.is_set() or self.clock()>=self.deadline:return self.summary()
            # Only this single scoped continuation is permitted. Native host
            # checks exact current URL, generation and visibility again.
            self.stage='WAIT_DESTINATION';self.generation=generation;self.destination=target['url']
            self.detail='Solicitei a abertura do resultado correspondente.'
            outcome=host.call('navigate',key,{'url':self.destination,'expected_url':ctx['url'],'expected_generation':generation})
            if not outcome.get('ok'):
                self.stage='CONTEXT_CHANGED';self.detail='A navegação do resultado não foi confirmada.'
            return self.summary()
        except Exception as exc:
            self.stage='FAILED';self.detail='Investigação interrompida ('+type(exc).__name__+').';return self.summary()
        finally:self.lock.release()
