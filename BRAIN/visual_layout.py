"""Bounded C.5B/C.5F layout pass for generated declarative scenes.

Coordinates are in canonical scene units. Text extents are estimates, not
measured SVG glyphs. Never move geometric objects or infer anatomy from
bounding boxes. Explicit imported scenes do not use this optimizer.
"""
import math
import unicodedata

W,H=1000,700
MARGIN=8

def text_box(row):
    _,x,y,label,_,size=row
    # Conservative approximate font metrics. Combining marks have no advance.
    units=sum(0 if unicodedata.combining(c) else 1 if unicodedata.east_asian_width(c) in ('W','F') else .64 for c in label)
    half=max(size*.5,units*size/2)+4
    high=size*.7+3
    return (x-half,y-high,x+half,y+high)

def intersection(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))

def area(a):
    return (a[2]-a[0])*(a[3]-a[1])

def inside(a,b):
    return a[0]>=b[0] and a[1]>=b[1] and a[2]<=b[2] and a[3]<=b[3]

def text_in_canvas(box):
    return inside(box,(MARGIN,MARGIN,W-MARGIN,H-MARGIN))

def audit_scene(spec):
    shapes=spec['shapes']
    labels=[(i,text_box(row)) for i,row in enumerate(shapes) if row[0]=='text']
    clipped=[i for i,box in labels if not text_in_canvas(box)]
    collisions=[[i,j] for k,(i,a) in enumerate(labels) for j,b in labels[k+1:] if intersection(a,b)>0]
    boxes=[(i,(r[1],r[2],r[1]+r[3],r[2]+r[4])) for i,r in enumerate(shapes)
           if r[0] in ('rect','ellipse') and r[-1]!='none']
    # Bounding-box intersection is a cue, not proof of unintended overlap.
    crossings=[[i,j] for k,(i,a) in enumerate(boxes) for j,b in boxes[k+1:]
               if not inside(a,b) and not inside(b,a) and intersection(a,b)>=.35*min(area(a),area(b))]
    return {'label_collision_pairs':collisions,'label_margin_violations':clipped,
            'shape_overlap_hints':crossings}

def improve_scene_layout(spec):
    """Move only colliding/clipped labels by a bounded local displacement.

    Use original anchors; prefer the nearest free position. No scaling,
    content deletion, object repositioning or claimed semantic correction.
    """
    from visual_representation import validate_visual
    original=validate_visual(spec)
    if original['type']!='scene':raise ValueError('Cena requerida.')
    shapes=[list(r) for r in original['shapes']]
    labels=[i for i,r in enumerate(shapes) if r[0]=='text']
    initial=audit_scene(original)
    moved=[]
    for i in labels:
        row=shapes[i]
        old=text_box(row)
        others=[text_box(shapes[j]) for j in labels if j!=i]
        if text_in_canvas(old) and not any(intersection(old,b)>0 for b in others):continue
        x,y,size=row[1],row[2],row[5]
        # Up to two and a half font heights, retaining the local association.
        step=max(4,size/2)
        offsets=[(dx*step,dy*step) for dx in range(-5,6) for dy in range(-5,6)
                 if 0<math.hypot(dx,dy)<=5]
        offsets.sort(key=lambda p:(p[0]**2+p[1]**2,abs(p[0]),p[1],p[0]))
        for dx,dy in offsets:
            candidate=list(row);candidate[1]=x+dx;candidate[2]=y+dy
            box=text_box(candidate)
            if text_in_canvas(box) and not any(intersection(box,b)>0 for b in others):
                shapes[i]=candidate;moved.append(i);break
    final=validate_visual({**original,'shapes':shapes})
    after=audit_scene(final)
    return final,{'method':'ESTIMATED_LOCAL_LABEL_LAYOUT','moved_labels':moved,
                  'before':initial,'after':after,
                  'label_layout_clear':not after['label_collision_pairs'] and not after['label_margin_violations'],
                  'shape_relationships_verified':False}


def flat_assembly_review(spec):
    """Cheap opportunity detector, not a semantic classifier.

    A labelled multi-component illustration with a dominant containing box
    may benefit from explicit object relationships. Never infer that the
    enclosing shape is actually a semantic parent, or that overlap is wrong.
    """
    if spec.get('type')!='scene':return None
    rows=spec['shapes']
    labels=[r for r in rows if r[0]=='text' and r[4]!='none']
    if len(labels)<3:return None
    boxes=[(r[1],r[2],r[1]+r[3],r[2]+r[4]) for r in rows
           if r[0] in ('rect','ellipse') and r[-1]!='none']
    if len(boxes)<4:return None
    enclosing=max(boxes,key=area)
    components=[b for b in boxes if b!=enclosing and area(b)<.65*area(enclosing) and
                enclosing[0]<=(b[0]+b[2])/2<=enclosing[2] and
                enclosing[1]<=(b[1]+b[3])/2<=enclosing[3]]
    if len(components)<3:return None
    return 'FLAT_LABELLED_CONTAINMENT_CANDIDATE'
