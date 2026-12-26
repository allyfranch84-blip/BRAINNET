"""Scope existing control requests before service discovery; no authority."""
from situated_web_intent import normalized_words,observation_only,effect_evidence,CONTROL_CUES
from situated_desktop_intent import mentioned_windows

def locate_request(text):
    # A read-only effect hint; the model still chooses an observed object.
    if observation_only(text):return False
    tokens=normalized_words(text)
    if not tokens or set(tokens)&{'nao','nunca','jamais','nem','evite'}:return False
    if tokens[:2] in (['por','favor'],['por','gentileza']):tokens=tokens[2:]
    if not tokens:return False
    verbs={'localize','localizar','identifique','identificar','encontre','encontrar'}
    if tokens[0] in verbs:return True
    if tokens[0] in ('no','na','nos','nas','em'):
        from situated_web_intent import EFFECT_CUES
        return next((w for w in tokens[1:] if w in EFFECT_CUES or w in verbs),None) in verbs
    return False

def scoped_prefix(text):
    from situated_web_intent import EFFECT_CUES
    tokens=normalized_words(text)
    if tokens[:2] in (['por','favor'],['por','gentileza']):tokens=tokens[2:]
    if not tokens or tokens[0] not in ('no','na','nos','nas','em'):return ''
    verbs=EFFECT_CUES|{'localize','localizar','identifique','identificar','encontre','encontrar'}
    end=next((i for i,w in enumerate(tokens[1:],1) if w in verbs),None)
    return ' '.join(tokens[1:end]) if end is not None else ''


def scoped_effect_matches(text,action):
    # An explicit positioning request is not permission to focus/click.
    from intent_grounding import MOVE_CUES,CLICK_CUES
    from situated_web_intent import NAVIGATION_CUES
    tokens=set(normalized_words(text))
    click=bool(tokens&(CLICK_CUES|{'click','foque','focar','ative','ativar'}))
    move=bool(tokens&(MOVE_CUES-NAVIGATION_CUES))
    if click and move:return False
    if locate_request(text):return action=='locate_control'
    if move:return action=='move_to_control'
    if click:return action in ('focus_field','interact_control')
    return False


def scoped_desktop_request(bridge,text):
    """Only current observed application names in an explicit scope.
    Never choose a window, launch a service, or synthesize user commands."""
    if not isinstance(text,str) or observation_only(text):return None
    tokens=normalized_words(text)
    if tokens[:2] in (['por','favor'],['por','gentileza']):tokens=tokens[2:]
    if not tokens or tokens[0] not in ('no','na','nos','nas','em'):return None
    locate=locate_request(text)
    if not locate and not any(effect_evidence(text, a) for a in ('move_to_control', 'interact_control')):
        return None
    present=getattr(getattr(bridge,'_kernel',None),'perceptual_present',None)
    if present is None:return None
    try:
        from cognitive_context import live_windows
        rows=live_windows(present.snapshot())
        prefix=scoped_prefix(text)
        if not prefix:return None
        matches=mentioned_windows(prefix,{str(i):w for i,w in enumerate(rows) if w.get('minimized') is False})
    except (OSError,ValueError,TypeError,AttributeError):return None
    if not matches:return None
    return {'locate_only':locate,'matched_count':len(matches),'action_authorized':False}

def discovery_conflict(text):
    """Veto converting an existing-control effect into a service query.
    Not a positive motor trigger. Compound/report language remains unexecuted."""
    tokens=set(normalized_words(text))
    from situated_web_intent import NAVIGATION_CUES
    # Polysemous verbs such as 'coloque' also express opening a service.
    # Do not veto them without distinct control evidence.
    return bool(tokens & (CONTROL_CUES-NAVIGATION_CUES) or locate_request(text))
