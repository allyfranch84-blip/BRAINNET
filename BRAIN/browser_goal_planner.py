"""Bounded goal/method composition for the native browser.

A missing tab is a satisfiable prerequisite, not a missing capability.
No model-generated URLs, background actions or implicit external launches.
A shell request is not a verified effect. Native status can reconcile it.
"""
from dataclasses import dataclass
import re
import time
from threading import RLock
from internal_browser import public_initial_url, contextual_site_intent, search_url


@dataclass(frozen=True)
class WebGoal:
    url: str
    kind: str = 'open'
    # Search is an intermediate discovery result, not an opened institution.
    target_label: str = ''


def identify_service_request(text):
    """Identify the navigation prerequisite of a scoped delegation."""
    if not isinstance(text,str) or len(text)>300 or any(ord(c)<32 for c in text):
        return None
    match=re.fullmatch(
        r'no navegador interno\s*[, :]\s*(?:peça (?:para|ao?|à)|solicite (?:ao?|à))\s+'
        r'(?:[oa]\s+)?([\w.-]+(?: [\w.-]+){0,3}?)\s+(?:para |que )?'
        r'(?:fazer|faça|criar|crie|produzir|produza|explicar|explique)\s+[^;?]+[.!]?',
        text.strip(),re.I)
    if match is None:
        return None
    service=match[1]
    if re.search(r'\b(?:meu|minha|nosso|nossa|senha|token|arquivo)\b',service,re.I):
        return None
    return WebGoal(search_url('google',service),'discover',service)


def identify_goal(text):
    site=contextual_site_intent(text)
    if site is not None:
        return WebGoal(site)
    # Only explicit web-scope requests can transmit an unknown name to search.
    # Never transform arbitrary app names, private notes or questions into search.
    if not isinstance(text,str) or len(text)>300 or any(ord(c)<32 for c in text):
        return None
    match=re.fullmatch(r'(?:abra|abrir|acesse|acessar|navegue para)\s+(?:o\s+)?(?:site|p[aá]gina)(?:\s+(?:oficial|web))?\s+(?:(?:d[oaes]|d[oa]s)\s+)?(.+?)[.!]?',text.strip(),re.I)
    if not match:return None
    target=match[1].strip()
    if not target or len(target)>160 or re.search(r'[;?]|\b(?:depois|em seguida|e (?:clique|digite|envie|abra|acesse)|senha|password|token)\b',target,re.I):
        return None
    return WebGoal(search_url('google',target),'discover',target)


def same_destination(a,b):
    try:return public_initial_url(a)==public_initial_url(b)
    except (ValueError,TypeError):return False


def choose_method(goal,*,shell,native,shell_available,external_scope=False):
    """Select a method from independently grounded capabilities.

    Never confuse a transport failure with a confirmed missing native tab.
    Do not switch an explicitly requested external scope or a changing tab.
    """
    if external_scope:return 'EXTERNAL_SCOPE'
    if shell and shell['local_start']:return 'INITIAL_TAB'
    if native.get('ok') and native.get('scope')=='INTERNAL_BROWSER':
        if (shell and shell['tab_id']!=native.get('tab_id')) or native.get('status')!='LOADED':
            return 'REOBSERVE'
        if same_destination(native.get('url'),goal.url):return 'ALREADY_LOADED'
        return 'NAVIGATE_ACTIVE'
    if shell:return 'REOBSERVE'
    if shell_available and native.get('ok') and native.get('scope')=='NONE':
        return 'CREATE_TAB_AND_NAVIGATE'
    return 'CAPABILITY_UNCONFIRMED'


def describe_plan(goal,method):
    prefix={
        'INITIAL_TAB':['revalidate_selected_initial_tab','navigate'],
        'NAVIGATE_ACTIVE':['revalidate_active_tab','navigate'],
        'CREATE_TAB_AND_NAVIGATE':['request_tab_with_destination','wait_for_native_initialization'],
        'ALREADY_LOADED':['observe_loaded_destination'],
        'REOBSERVE':['reobserve_selected_tab'],
        'EXTERNAL_SCOPE':['respect_explicit_external_scope'],
        'CAPABILITY_UNCONFIRMED':['inspect_native_capability'],
    }[method]
    return {'goal':goal.kind,'method':method,'steps':prefix+['verify_destination'],
            'verification':'PENDING','goal_verified':False,
            'expected_effect':'native_loaded_requested_https_destination'}


def public_navigation_receipt(receipt):
    """Expose only navigation status, never the private document identity.

    The full receipt remains session-local in BrowserGoalTracker for
    exact document revalidation by the plan consumer.
    """
    if not isinstance(receipt, dict):
        return None
    fields = ('status', 'method', 'goal', 'goal_verified', 'content_verified')
    return {key: receipt[key] for key in fields if key in receipt}


class BrowserGoalTracker:
    """Session-only pending receipts, reconciled by trusted shell observations.

    At most one outstanding browser goal; no persistence of user targets.
    Observing a destination does not prove the page content or its truth.
    """
    def __init__(self,clock=time.monotonic):
        self.clock=clock;self.lock=RLock();self.pending=None;self.last=None

    def request(self,goal,method,*,tab_id=None,previous_generation=None):
        with self.lock:
            self.pending={'url':goal.url,'kind':goal.kind,'method':method,
                          'tab_id':tab_id,'previous_generation':previous_generation,
                          'expires':self.clock()+45}
            self.last={'status':'PENDING','method':method,'goal':goal.kind,'goal_verified':False}

    def observe(self,action,key,state,*,requested_url=None):
        with self.lock:
            p=self.pending
            if not p:return None
            if self.clock()>=p['expires']:
                self.pending=None
                self.last={'status':'VERIFICATION_EXPIRED','method':p['method'],'goal':p['kind'],'goal_verified':False}
                return dict(self.last)
            if p['tab_id'] is None:
                # A new-tab handoff has no native identity until the shell
                # requests show for the same original destination.
                if action!='show' or not same_destination(requested_url,p['url']) or not state.get('ok'):
                    return None
                p['tab_id']=key
            if key!=p['tab_id']:return None
            if action=='close':
                status='TAB_CLOSED'
            elif not state.get('ok') or not state.get('visible'):
                return None
            elif state.get('status') in ('NAVIGATION_FAILED','BLOCKED','UNAVAILABLE'):
                status=state['status']
            elif state.get('status')!='LOADED':
                return None
            elif (type(state.get('generation')) is not int or state['generation']<0
                    or (p['previous_generation'] is not None and state['generation']<=p['previous_generation'])):
                return None
            elif p['kind'] in ('discover','search'):
                # The search engine may add regional/transport parameters.
                # Keep the requested query, trusted search origin and document
                # identity checks; a search never confirms a service identity.
                from browser_goal_sequence import same_search
                status=('SEARCH_LOADED' if p['kind']=='discover' else 'DESTINATION_LOADED') if same_search(state.get('url'),p['url']) else 'DESTINATION_UNCONFIRMED'
            elif not same_destination(state.get('url'),p['url']):
                status='DESTINATION_UNCONFIRMED'
            else:
                status='SEARCH_LOADED' if p['kind']=='discover' else 'CANDIDATE_LOADED' if p['kind']=='candidate' else 'DESTINATION_LOADED'
            self.pending=None
            self.last={'status':status,'method':p['method'],'goal':p['kind'],
                       'goal_verified':status=='DESTINATION_LOADED',
                       'content_verified':False}
            if status in ('DESTINATION_LOADED','SEARCH_LOADED','CANDIDATE_LOADED'):
                self.last.update(tab_id=key,generation=state['generation'],url=state['url'])
            return dict(self.last)

    def bound_tab(self):
        """Read-only identity for cancellation on explicit tab switching."""
        with self.lock:
            return (self.pending or self.last or {}).get('tab_id')

    def summary(self):
        with self.lock:
            if self.pending and self.clock()>=self.pending['expires']:
                p=self.pending;self.pending=None
                self.last={'status':'VERIFICATION_EXPIRED','method':p['method'],
                           'goal':p['kind'],'goal_verified':False}
            return dict(self.last) if self.last else None
