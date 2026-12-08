"""Pure cooperative checks; persistence requires conditional Git update."""
from pathlib import PurePosixPath
DONE = {"INTEGRATED", "OPERATIONAL_VERIFIED"}
def normalize(path):
    p = PurePosixPath(path.replace('\\', '/').casefold())
    if p.is_absolute() or '..' in p.parts or not p.parts or ':' in str(p):
        raise ValueError('invalid repository path')
    return p.parts
def overlaps(a,b):
    a,b=normalize(a),normalize(b)
    n=min(len(a),len(b))
    return a[:n]==b[:n]
def can_claim(state,agent,task,paths,resources=()):
    if state['paused'] or state['mode']!='ACTIVE': return False,'paused/inactive'
    if state['agents'].get(agent,{}).get('status')!='ACTIVE': return False,'agent inactive'
    t=state['tasks'].get(task)
    if not t or t['owner']!=agent or t['status'] not in {'READY','ACTIVE'}: return False,'task not eligible'
    if any(state['tasks'].get(d,{}).get('status') not in DONE for d in t.get('depends_on',[])): return False,'dependency incomplete'
    if any(state['tasks'].get(d,{}).get('status')!='OPERATIONAL_VERIFIED' for d in t.get('depends_on_operational',[])): return False,'operational dependency incomplete'
    try:
        if not paths: return False,'missing paths'
        for p in paths: normalize(p)
        for key,r in state['reservations'].items():
            if key!=task and any(overlaps(a,b) for a in paths for b in r['paths']): return False,'path conflict'
    except ValueError: return False,'invalid path'
    for r in resources:
        if r not in state['resources'] or state['resources'][r] not in (None,task): return False,'resource unavailable'
    return True,'eligible'
