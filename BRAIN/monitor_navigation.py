"""Resolve monitor identities and plan owned-pointer paths on observed geometry."""
import math
import re
from collections import deque
from own_cursor import fold,contains


def monitor_number(device):
    # GDI device number, not necessarily the Windows Settings Identify number.
    m=re.search(r'(?:^|\\)DISPLAY([1-9][0-9]*)$',str(device),re.I)
    return int(m[1]) if m else None


def monitor_label(monitor):
    n=monitor_number(monitor['id'])
    return (f'Monitor {n}' if n is not None else monitor['id'])+(' (principal)' if monitor.get('primary') else '')


def monitor_move_intent(text):
    if not isinstance(text,str) or len(text)>300:return None
    s=fold(text)
    if '?' in s:return None
    m=re.fullmatch(r'(?:mova|mover|movimente|desloque|leve|posicione) (?:(?:o|seu|o seu) )?(?:proprio )?(?:mouse|cursor|ponteiro)(?: (?:proprio|virtual|da brainnet))? (?:para|ate|no|na) (?:(?:o|a) )?(?:monitor|tela) (?:numero )?([0-9]{1,4}|principal)',s)
    if not m:return None
    return int(m[1]) if m[1].isdigit() else m[1]


def resolve_monitor(monitors,selector):
    matches=[m for m in monitors if (m.get('primary') is True if selector=='principal' else monitor_number(m['id'])==selector)]
    if len(matches)!=1:raise ValueError('Monitor solicitado não identificado de forma única na topologia atual.')
    return matches[0]


def center(rect):
    l,t,r,b=rect
    return ((l+r)//2,(t+b)//2)


def plan_owned_cursor_test(monitors, position, selector=2):
    """A bounded excursion inside one explicitly selected GDI display."""
    if type(selector) is not int or selector not in (1,2):
        raise ValueError('Monitor experimental inválido.')
    monitor=resolve_monitor(monitors,selector)
    rect=tuple(monitor['rect'])
    origin=tuple(position) if position is not None and contains(rect,position) else center(rect)
    from own_cursor import desktop_path
    return desktop_path([rect],origin,'any',100),monitor


def portal(a,b):
    """Two adjacent pixels across a shared edge; gaps are not traversable."""
    y0,y1=max(a[1],b[1]),min(a[3],b[3])
    x0,x1=max(a[0],b[0]),min(a[2],b[2])
    if x0<x1 and y0<y1:
        p=((x0+x1)//2,(y0+y1)//2)
        return p,p
    if y0<y1:
        y=(y0+y1)//2
        if a[2]==b[0]:return (a[2]-1,y),(b[0],y)
        if b[2]==a[0]:return (a[0],y),(b[2]-1,y)
    if x0<x1:
        x=(x0+x1)//2
        if a[3]==b[1]:return (x,a[3]-1),(x,b[1])
        if b[3]==a[1]:return (x,a[1]),(x,b[3]-1)
    return None


def plan_monitor_path(monitors,position,selector):
    target=resolve_monitor(monitors,selector)
    return plan_point_path(monitors,position,center(target['rect']))

def plan_point_path(monitors,position,point,*,examples=(),motion_receipt=None):
    targets=[m for m in monitors if contains(m['rect'],point)]
    if len(targets)!=1:raise ValueError('Ponto de destino fora dos monitores ou ambíguo.')
    target=targets[0]
    rects=[tuple(m['rect']) for m in monitors]
    destination=tuple(target['rect'])
    if position is None:
        position=center(next((tuple(m['rect']) for m in monitors if m.get('primary')),rects[0]))
    position=tuple(position)
    origins=[i for i,r in enumerate(rects) if contains(r,position)]
    if len(origins)!=1:raise ValueError('Posição própria fora dos monitores ou ambígua.')
    src=origins[0];dst=rects.index(destination)
    end=tuple(point)
    # BFS over observed shared edges, with a path inside each monitor.
    queue=deque([src]);parent={src:None}
    while queue and dst not in parent:
        i=queue.popleft()
        for j,r in enumerate(rects):
            if j not in parent and portal(rects[i],r) is not None:
                parent[j]=i;queue.append(j)
    if dst not in parent:raise ValueError('Não há caminho contínuo entre os monitores observados.')
    chain=[dst]
    while parent[chain[-1]] is not None:chain.append(parent[chain[-1]])
    chain.reverse()
    waypoints=[position]
    for i,j in zip(chain,chain[1:]):waypoints.extend(portal(rects[i],rects[j]))
    waypoints.append(end)
    length=sum(math.dist(a,b) for a,b in zip(waypoints,waypoints[1:]))
    from own_cursor import motion_profile,smooth_segment
    points=[position]
    if motion_receipt is not None:motion_receipt['profile']='minimum_jerk'
    # Bound travel frames while retaining all actual monitor crossing portals.
    total_frames=max(14,min(140,round(14+length/17)))
    for a,b in zip(waypoints,waypoints[1:]):
        n=max(1,round(total_frames*math.dist(a,b)/max(1,length)))
        profile=None
        if src==dst and examples:
            try:profile=motion_profile(a,b,examples)
            except (ValueError,TypeError,ImportError):pass
        segment=smooth_segment(a,b,n,profile)
        if profile:
            if all(contains(destination,p) for p in segment):
                if motion_receipt is not None:motion_receipt['profile']='qfhrr_observed_shape'
            else:segment=smooth_segment(a,b,n)
        points.extend(segment[1:])
    if len(points)>256 or not all(any(contains(r,p) for r in rects) for p in points):
        raise ValueError('Trajetória não confirmada na geometria observada.')
    return points,target
