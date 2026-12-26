"""Brainnet-owned pointer identity and desktop-independent trajectory geometry.

The screen position is the canonical representation when the host can map it.
Native Windows has one system cursor. This module never sets it or injects
global mouse input. Browser CDP is a specialised adapter, not the identity.
"""
import math
import re
import unicodedata
from browser_pointer_gesture import SHAPES, gesture_intent, path_for
from browser_local_motor import cursor_intent

DIRECTIONS={'direita':(1,0),'esquerda':(-1,0),'cima':(0,-1),'baixo':(0,1),
            'right':(1,0),'left':(-1,0),'up':(0,-1),'down':(0,1)}

def fold(text):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',text.casefold())
                       if not unicodedata.combining(c)).split()).rstrip('.!')

def _one_edit(a,b):
    if a==b or abs(len(a)-len(b))>1:return False
    if len(a)==len(b):
        diff=[i for i,(x,y) in enumerate(zip(a,b)) if x!=y]
        return len(diff)==1 or (len(diff)==2 and diff[1]==diff[0]+1
                                and a[diff[0]:diff[1]+1]==b[diff[0]:diff[1]+1][::-1])
    short,long=sorted((a,b),key=len)
    return any(long[:i]+long[i+1:]==short for i in range(len(long)))

def own_cursor_intent(text):
    result=_strict_own_cursor_intent(text) or _transposed_cursor_noun(text)
    if result is not None:return result
    if not isinstance(text,str) or len(text)>300:return None
    words=fold(text).split()
    if not words:return None
    verbs=('mova','mover','movimente','desloque')
    if words[0] not in verbs and not any(_one_edit(words[0],verb) for verb in verbs):
        return None
    # Never repair negations, targets, numbers, or effect classes.
    vocabulary=('qualquer','direcao','direita','esquerda','cima','baixo')
    if words[0] not in verbs:vocabulary=verbs
    candidates=[]
    for index,word in enumerate(words):
        if len(word)<4 or word in vocabulary or (vocabulary==verbs and index!=0):continue
        for target in vocabulary:
            if _one_edit(word,target):
                corrected=words[:];corrected[index]=target
                intent=_strict_own_cursor_intent(' '.join(corrected))
                if intent and intent['gesture'] in ('any','direita','esquerda','cima','baixo'):
                    candidates.append(intent)
    return candidates[0] if candidates and all(c==candidates[0] for c in candidates) else None

def _transposed_cursor_noun(text):
    """One adjacent transposition in the owned-pointer noun only.
    The entire resulting command still has to satisfy the strict motion
    grammar. No repair of negations, ownership, verbs, targets, or numbers.
    """
    if not isinstance(text,str) or len(text)>300:return None
    words=fold(text).split()
    if not words or words[0] not in ('mova','mover','movimente','desloque'):return None
    candidates=[]
    for index,word in enumerate(words[1:],1):
        if word in ('mouse','cursor','ponteiro'):continue
        for noun in ('mouse','cursor','ponteiro'):
            if len(word)!=len(noun):continue
            diff=[i for i,(a,b) in enumerate(zip(word,noun)) if a!=b]
            if len(diff)!=2 or diff[1]!=diff[0]+1 or word[diff[0]:diff[1]+1]!=noun[diff[0]:diff[1]+1][::-1]:continue
            repaired=words[:];repaired[index]=noun
            intent=_strict_own_cursor_intent(' '.join(repaired))
            if intent and intent['gesture'] in ('any','direita','esquerda','cima','baixo'):candidates.append(intent)
    return candidates[0] if len(candidates)==1 else None

def direct_motion(text):
    """Complete movement imperatives only; bounded noun typo repair is safe."""
    intent=_strict_own_cursor_intent(text) or _transposed_cursor_noun(text)
    if intent and intent['gesture'] in (*SHAPES,'any','direita','esquerda','cima','baixo'):
        return intent


def _strict_own_cursor_intent(text):
    if not isinstance(text,str) or len(text)>300:return None
    s=fold(text)
    if '?' in s:return None
    scope='auto'
    match=re.search(r' (no windows|na area de trabalho|no desktop|no sistema|no navegador(?: interno)?|nesta aba)$',s)
    if match:
        scope='browser' if 'navegador' in match[1] or match[1]=='nesta aba' else 'desktop'
        s=s[:match.start()]
    # Physical input remains accessible only through explicit legacy lab
    # commands, not ordinary cursor language.
    if re.search(r'\b(?:fisico|do usuario|meu mouse|meu cursor)\b',s):return None
    gesture=gesture_intent(s) or cursor_intent(s)
    if gesture:return {'gesture':gesture,'distance':None,'scope':scope}
    own=r'(?:(?:o|seu|o seu|um) )?(?:proprio )?(?:mouse|cursor|ponteiro)(?: (?:proprio|virtual|da brainnet|interno))?'
    prefix=r'(?:mova|mover|movimente|desloque) '+own+r' (?:lentamente )?'
    unit=r'(?:pixels?|pixeis|px)'
    direction=r'(direita|esquerda|cima|baixo)'
    suffix=r'(?:,? sem clicar)?'
    m=re.fullmatch(prefix+r'(\d{1,4}) '+unit+r' para (?:a )?'+direction+suffix,s)
    if m:
        distance=int(m[1]);gesture=m[2]
    else:
        m=re.fullmatch(prefix+r'para (?:a )?'+direction+r'(?: (\d{1,4}) '+unit+r')?'+suffix,s)
        if m:gesture=m[1];distance=int(m[2]) if m[2] else None
        elif re.fullmatch(prefix+r'em qualquer direcao'+suffix,s):gesture='any';distance=None
        else:return None
    if distance is not None and not 1<=distance<=1200:
        return {'gesture':'invalid','distance':distance,'scope':scope}
    return {'gesture':gesture,'distance':distance,'scope':scope}

def contains(rect,point):
    return rect[0]<=point[0]<rect[2] and rect[1]<=point[1]<rect[3]

def screen_to_browser(position,rect,width,height):
    if not position or not rect or not contains(rect,position):return None
    l,t,r,b=rect
    if min(r-l,b-t,width,height)<=0:return None
    return {'x':min(width-1,round((position[0]-l)*width/(r-l))),
            'y':min(height-1,round((position[1]-t)*height/(b-t))),
            'width':width,'height':height}

def browser_to_screen(point,rect,width,height):
    if not rect or min(rect[2]-rect[0],rect[3]-rect[1],width,height)<=0:return None
    return (min(rect[2]-1,rect[0]+round(point[0]*(rect[2]-rect[0])/width)),
            min(rect[3]-1,rect[1]+round(point[1]*(rect[3]-rect[1])/height)))

def desktop_path(rects,position,gesture,distance=None):
    rects=[tuple(r) for r in rects if len(r)==4 and r[0]<r[2] and r[1]<r[3]]
    if not rects:raise ValueError('Monitores não identificados.')
    if position is None:
        l,t,r,b=next((r for r in rects if contains(r,(0,0))),rects[0])
        position=((l+r)//2,(t+b)//2)
    if not any(contains(r,position) for r in rects):raise ValueError('Cursor fora dos monitores atuais.')
    if gesture in SHAPES:
        l,t,r,b=next(rect for rect in rects if contains(rect,position))
        local={'x':position[0]-l,'y':position[1]-t,'width':r-l,'height':b-t}
        return [(x+l,y+t) for x,y in path_for(r-l,b-t,local,gesture)]
    distance=100 if distance is None else distance
    if type(distance) is not int or not 1<=distance<=1200:raise ValueError('Distância inválida.')
    directions=('direita','esquerda','baixo','cima') if gesture=='any' else (gesture,)
    for direction in directions:
        if direction not in DIRECTIONS:continue
        dx,dy=DIRECTIONS[direction]
        # Validate every pixel against the union of real monitors, including
        # gaps in an irregular multi-monitor desktop.
        if not all(any(contains(rect,(position[0]+dx*i,position[1]+dy*i)) for rect in rects)
                   for i in range(distance+1)):continue
        steps=max(10,min(100,math.ceil(distance/8)))
        points=[tuple(position)]
        for i in range(1,steps+1):
            u=i/steps;u=u*u*(3-2*u)
            xy=(position[0]+round(dx*distance*u),position[1]+round(dy*distance*u))
            if xy!=points[-1]:points.append(xy)
        return points
    raise ValueError('Trajetória sai dos monitores disponíveis.')


def plan_desktop_motion(rects,position,gesture,distance=None):
    """Simulate first; preserve direction and reuse strict trajectory validation."""
    if gesture in SHAPES:
        return desktop_path(rects,position,gesture,distance),None
    rects=[tuple(r) for r in rects if len(r)==4 and r[0]<r[2] and r[1]<r[3]]
    if not rects:raise ValueError('Monitores não identificados.')
    if position is None:
        l,t,r,b=next((r for r in rects if contains(r,(0,0))),rects[0])
        position=((l+r)//2,(t+b)//2)
    position=tuple(position)
    if not any(contains(r,position) for r in rects):raise ValueError('Cursor fora dos monitores atuais.')
    requested=100 if distance is None else distance
    if type(requested) is not int or not 1<=requested<=1200:raise ValueError('Distância inválida.')
    directions=('direita','esquerda','baixo','cima') if gesture=='any' else (gesture,)
    options=[]
    for direction in directions:
        if direction not in DIRECTIONS:continue
        dx,dy=DIRECTIONS[direction]
        reachable=0
        for i in range(1,requested+1):
            if not any(contains(rect,(position[0]+dx*i,position[1]+dy*i)) for rect in rects):break
            reachable=i
        options.append((reachable,direction))
    if not options:raise ValueError('Direção inválida.')
    reachable,direction=max(options,key=lambda option:option[0])
    plan={'requested_px':requested,'planned_px':reachable,'direction':direction,
          'limited_by_geometry':reachable<requested}
    if not reachable:return [],plan
    return desktop_path(rects,position,direction,reachable),plan


def replay_path(rects,demo):
    """Replay only the shape of a gesture, aligned to a freshly observed button."""
    rect,target,offsets=demo
    if rect not in rects or not 2<=len(offsets)<=120 or offsets[-1]!=(0,0):
        raise ValueError('Demonstração fora do contexto.')
    points=[(target[0]+dx,target[1]+dy) for dx,dy in offsets]
    if not all(contains(rect,p) for p in points) or len(set(points))<2:
        raise ValueError('Trajetória fora da tela.')
    return points


def motion_signature(dx,dy,engine):
    """Small QFHRR key of relative direction and travel scale, no screen identity."""
    distance=math.hypot(dx,dy)
    if distance<16:return None
    direction=round(math.atan2(dy,dx)*4/math.pi)%8
    scale=int(round(math.log2(distance/64)))
    return engine.bundle([engine.generate_vector('cursor-direction:'+str(direction)),
                          engine.generate_vector('cursor-scale:'+str(scale))])

def motion_profile(start,end,examples):
    """Retrieve one bounded shape from already observed, local human examples.

    Examples are existing relative demonstration paths, not clicks or authority.
    The profile transfers only lateral geometry; time is a smooth baseline,
    since demonstration samples are not timestamped. No absolute point is stored.
    """
    if not examples:return None
    dx,dy=end[0]-start[0],end[1]-start[1]
    distance=math.hypot(dx,dy)
    if distance<16:return None
    from qfhrr_core import QFHRRHyperdimensionalEngine
    engine=QFHRRHyperdimensionalEngine(dimension=512,sparsity=1.0)
    query=motion_signature(dx,dy,engine)
    best=None
    for path in tuple(examples)[:8]:
        if not isinstance(path,(tuple,list)) or not 4<=len(path)<=120 or path[-1]!=(0,0):continue
        if any(not isinstance(p,(tuple,list)) or len(p)!=2 or any(type(v) is not int for v in p) for p in path):continue
        sx,sy=path[0];ax,ay=-sx,-sy
        d=math.hypot(ax,ay)
        if not 16<=d or not .5<=distance/d<=2.0 or (dx*ax+dy*ay)/(distance*d)<.70:continue
        score=engine.similarity(query,motion_signature(ax,ay,engine))
        if score<.55:continue
        samples=[(((x-sx)*ax+(y-sy)*ay)/(d*d), (-(x-sx)*ay+(y-sy)*ax)/(d*d)) for x,y in path]
        if any(not 0<=u<=1 or abs(v)>.12 for u,v in samples):continue
        if any(b[0]<a[0] for a,b in zip(samples,samples[1:])):continue
        # Resample on longitudinal progress, preserving the observed shape,
        # never the old absolute screen location.
        profile=[]
        for i in range(9):
            u=i/8
            if i in (0,8):profile.append(0.0);continue
            a,b=next(((a,b) for a,b in zip(samples,samples[1:]) if a[0]<=u<=b[0] and b[0]>a[0]),(None,None))
            if a is None:break
            profile.append(a[1]+(b[1]-a[1])*(u-a[0])/(b[0]-a[0]))
        if len(profile)==9 and (best is None or score>best[0]):best=(score,tuple(profile))
    return best[1] if best else None

def smooth_segment(start,end,frames,profile=None):
    """Minimum-jerk progress with optional bounded, observed lateral shape."""
    dx,dy=end[0]-start[0],end[1]-start[1]
    points=[tuple(start)]
    for i in range(1,frames+1):
        t=i/frames
        u=t*t*t*(10+t*(-15+6*t))
        v=0.
        if profile and i<frames:
            j=min(7,int(u*8));f=u*8-j
            v=profile[j]*(1-f)+profile[j+1]*f
        p=(round(start[0]+dx*u-dy*v),round(start[1]+dy*u+dx*v))
        if p!=points[-1]:points.append(p)
    return points


def _arrival_matches(gesture, destination, result, snapshot):
    """Check the marker against both the request and the current display registry."""
    path = result.get('trajectory')
    target = result.get('target_monitor')
    if not path or not target or result.get('status') != 'PATH_OBSERVED':
        return False
    if not snapshot or snapshot.get('status') != 'OBSERVED':
        return False
    end = tuple(path[-1])
    agent = next((c for c in snapshot['cursors'] if c['id'] == 'agent_0'), {})
    if (end != tuple(result.get('expected_position') or ())
            or agent.get('adapter') != 'WINDOWS_VISUAL'
            or tuple(agent.get('position') or ()) != end
            or agent.get('monitor_id') != target['id']
            or not any(m['id'] == target['id'] and tuple(m['rect']) == tuple(target['rect'])
                       for m in snapshot['monitors'])):
        return False
    if gesture == 'point':
        return end == tuple(destination)
    if gesture == 'supervisor_test':
        from monitor_navigation import monitor_number
        travel = sum(abs(a-b) for a, b in zip(path[0], end))
        return (monitor_number(target['id']) == (2 if destination is None else destination)
                and 0 < travel <= 100 and all(contains(target['rect'], p) for p in path))
    return True


def desktop_motion_receipt(gesture, destination, result, snapshot=None):
    """Only the owned marker's position can be verified here, never a GUI action."""
    observed = result.get('trajectory') or []
    verified = result.get('status') == 'PATH_OBSERVED' and len(set(map(tuple, observed))) > 1
    if gesture in ('monitor', 'point', 'supervisor_test'):
        from monitor_navigation import monitor_label
        target = result.get('target_monitor')
        verified = _arrival_matches(gesture, destination, result, snapshot)
        message=(f'Meu cursor próprio está no {monitor_label(target)}, posição {observed[-1]}. Não usei seu mouse.' if verified else
            'Ainda não confirmei o destino do cursor próprio: '+str(result.get('error') or result.get('status'))+'.')
    else:
        message=(f'Movi meu cursor próprio de {observed[0]} para {observed[-1]} no desktop Windows, sem movimentar seu ponteiro.' if verified else
            'Ainda não confirmei o deslocamento completo do cursor próprio: '+str(result.get('error') or result.get('status'))+'.')
    if verified and gesture in ('circulo','quadrado','retangulo','triangulo','oito','demonstration'):
        shape={'circulo':'círculo','retangulo':'retângulo','triangulo':'triângulo','demonstration':'demonstração'}.get(gesture,gesture)
        message=f'Tracei a trajetória ({shape}) com meu cursor próprio em {len(observed)} posições verificadas. Não cliquei.'
    motion=result.get('motion_plan')
    partial=False
    if motion is not None:
        achieved=sum(abs(a-b) for a,b in zip(observed[0],observed[-1])) if len(observed)>1 else 0
        verified=bool(verified and achieved==motion['planned_px'] and achieved>0)
        partial=verified and motion['limited_by_geometry']
        motion={**motion,'observed_px':achieved,'remaining_px':max(0,motion['requested_px']-achieved)}
        if partial:
            message=(f'Movi {achieved} de {motion["requested_px"]} pixels com meu cursor próprio, até {observed[-1]}. '
                     f'Os {motion["remaining_px"]} pixels restantes ultrapassam a área observada. Não movi seu mouse.')
        elif result.get('status')=='GEOMETRY_LIMIT':
            message='Meu cursor já está no limite nessa direção. Não executei movimento nem alterei a direção.'
        elif not verified:
            message='Ainda não confirmei o deslocamento planejado do cursor próprio.'
    status = result.get('status', 'GOAL_UNVERIFIED')
    if verified:
        status = 'PARTIAL_EFFECT_VERIFIED' if partial else 'EFFECT_VERIFIED'
    elif status in ('PATH_OBSERVED','EFFECT_VERIFIED','PARTIAL_EFFECT_VERIFIED'):
        status = 'GOAL_UNVERIFIED'
    return dict(status=status, reply=message, logs=[], dispatched=False, goal_verified=bool(verified and not partial),motion_plan=motion,
        own_cursor={'identity':'brainnet','adapter':'WINDOWS_VISUAL','coordinate_space':'WIN32_SCREEN',
                    'before':observed[0] if observed else None,'after':observed[-1] if observed else None,
                    'trajectory':observed,'motion_profile':result.get('profile'),'physical_input_dispatched':False,'window_position_verified':bool(verified),
                    'pixels_verified':False})
