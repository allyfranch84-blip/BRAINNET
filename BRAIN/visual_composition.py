"""C.5B/E: bounded conceptual object graph, layout, and v1 render plan.

The model supplies groups, local shapes and declared containment. The
compiler allocates space and resolves annotations. No site/subject-specific
templates, execution, observed UI, or durable memory.
"""
import math
import textwrap

MAX_OBJECTS=12
MAX_DEPTH=4
ANCHORS=('auto','center','top','bottom','left','right','top_left','top_right','bottom_left','bottom_right')
FRAMES=('ellipse','rect','none')
PREFERENCES={'auto':(.5,.5),'center':(.5,.5),'top':(.5,.15),'bottom':(.5,.85),
    'left':(.15,.5),'right':(.85,.5),'top_left':(.15,.15),'top_right':(.85,.15),
    'bottom_left':(.15,.85),'bottom_right':(.85,.85)}

def _error(code,path):
    from visual_scene import VisualDraftError
    raise VisualDraftError(code,path)

def _fits(child,parent,frame):
    x,y,w,h=child;px,py,pw,ph=parent
    pad=min(pw,ph)*.035
    if x<px+pad or y<py+pad or x+w>px+pw-pad or y+h>py+ph-pad:return False
    if frame=='ellipse':
        rx=pw/2-pad;ry=ph/2-pad;cx=px+pw/2;cy=py+ph/2
        return all(((a-cx)/rx)**2+((b-cy)/ry)**2<=1
                   for a in (x,x+w) for b in (y,y+h))
    return True

def _disjoint(a,b,gap):
    return (a[0]+a[2]+gap<=b[0] or b[0]+b[2]+gap<=a[0]
         or a[1]+a[3]+gap<=b[1] or b[1]+b[3]+gap<=a[1])

def _place(parent,frame,node,occupied):
    px,py,pw,ph=parent
    w=pw*node['width']/100;h=ph*node['height']/100
    ax,ay=PREFERENCES[node['anchor']]
    gap=min(pw,ph)*.025
    # A finite grid of candidates, with deterministic tie-breaking. Sizes
    # are not silently shrunk; an impossible proposal must be revised.
    candidates=[]
    for iy in range(21):
        for ix in range(21):
            x=px+(pw-w)*ix/20;y=py+(ph-h)*iy/20
            box=(x,y,w,h)
            if _fits(box,parent,frame) and all(_disjoint(box,b,gap) for b in occupied):
                score=(ix/20-ax)**2+(iy/20-ay)**2
                candidates.append((score,iy,ix,box))
    return min(candidates)[3] if candidates else None

def _local_parts(node,path):
    from visual_scene import compile_shape, validate_scene
    parts=node.get('parts')
    if not isinstance(parts,list) or len(parts)>16:_error('INVALID_OBJECT_PARTS',path+'.parts')
    rows=[]
    for i,part in enumerate(parts):
        if not isinstance(part,dict) or part.get('kind')=='text':_error('INVALID_LOCAL_PRIMITIVE',path+'.parts['+str(i)+']')
        try:
            row=compile_shape(part,i)
            # Validate local geometry in the same 1000 x 700 coordinate system.
            validate_scene({'version':1,'type':'scene','title':'Local','shapes':[row,['rect',0,0,1,1,'ink']]})
        except (ValueError,TypeError,OverflowError) as exc:
            from visual_scene import visual_failure_code
            _error(visual_failure_code(exc),path+'.parts['+str(i)+']')
        if row[0] in ('rect','ellipse','line','arrow','curve') and row[-1]!='none':
            rows.append(row)
        else:_error('INVALID_LOCAL_PRIMITIVE',path+'.parts['+str(i)+']')
    return rows

def _project(row,box):
    # Fit the local coordinate system uniformly into the assigned object.
    # Circles remain circles. An intentionally elongated motif is possible.
    x,y,w,h=box
    scale=min(w/1000,h/700)
    ox=x+(w-1000*scale)/2;oy=y+(h-700*scale)/2
    if row[0] in ('rect','ellipse'):
        a,b,c,d=row[1:5]
        return [row[0],ox+a*scale,oy+b*scale,c*scale,d*scale,row[-1]]
    coords=row[1:-1]
    return [row[0]]+[(ox if j%2==0 else oy)+v*scale for j,v in enumerate(coords)]+[row[-1]]

def _resolve_subunit_detail(row,box):
    """Minimum symbolic mark in scene units, preserving aspect and center.

    Only apply to genuinely positive subunit geometry after projection.
    Reject if the enlarged mark cannot remain in its allocated box.
    """
    if row[0] not in ('ellipse','rect') or min(row[3:5])>=1:return row,None
    _,x,y,w,h,color=row
    if min(w,h)<=0:return row,None
    factor=1/min(w,h)
    nw,nh=w*factor,h*factor
    nx,ny=x+(w-nw)/2,y+(h-nh)/2
    bx,by,bw,bh=box
    if nx<bx or ny<by or nx+nw>bx+bw or ny+nh>by+bh:return row,None
    # Avoid fractional roundoff below the public validator's minimum.
    nw=max(1,nw);nh=max(1,nh)
    return [row[0],nx,ny,nw,nh,color],factor

def compile_assembly(draft):
    from visual_scene import PALETTE,MAX_SHAPES
    from visual_representation import validate_visual
    from visual_layout import audit_scene
    nodes=draft.get('objects')
    if not isinstance(nodes,list) or not 1<=len(nodes)<=MAX_OBJECTS:
        _error('OBJECT_COUNT','visual.objects')
    by_id={};parts={};paths={}
    fields={'id','parent','label','frame','color','width','height','anchor','parts'}
    for i,n in enumerate(nodes):
        path='visual.objects['+str(i)+']'
        if not isinstance(n,dict) or set(n)!=fields:_error('INVALID_OBJECT_FIELDS',path)
        ident=n['id'];parent=n['parent'];label=n['label']
        if not isinstance(ident,str) or not 1<=len(ident)<=32 or not all(c.isalnum() or c in '_-' for c in ident) or ident in by_id:
            _error('INVALID_OBJECT_ID',path+'.id')
        if not isinstance(parent,str) or len(parent)>32:_error('INVALID_PARENT',path+'.parent')
        if not isinstance(label,str) or len(label)>48 or any(ord(c)<32 for c in label):_error('INVALID_OBJECT_LABEL',path+'.label')
        if n['frame'] not in FRAMES or n['color'] not in PALETTE[:-1] or n['anchor'] not in ANCHORS:
            _error('INVALID_OBJECT_STYLE',path)
        for key in ('width','height'):
            val=n[key]
            if type(val) not in (int,float) or not math.isfinite(val) or not 4<=val<=100:
                _error('INVALID_OBJECT_SIZE',path+'.'+key)
        by_id[ident]=n;paths[ident]=path
        parts[ident]=_local_parts(n,path)
    roots=[n for n in nodes if not n['parent']]
    if len(roots)!=1:_error('SINGLE_ROOT_REQUIRED','visual.objects')
    root=roots[0];root_id=root['id']
    children={ident:[] for ident in by_id}
    for n in nodes:
        if n is root:continue
        if n['parent'] not in by_id:_error('INVALID_PARENT',paths[n['id']]+'.parent')
        children[n['parent']].append(n)
    boxes={};order=[];visited=set()
    # A central work area reserves two external annotation rails.
    root_w=560*root['width']/100;root_h=580*root['height']/100
    root_box=(500-root_w/2,350-root_h/2,root_w,root_h)
    def visit(n,box,depth):
        ident=n['id']
        if ident in visited or depth>MAX_DEPTH:_error('INVALID_OBJECT_HIERARCHY',paths[ident])
        visited.add(ident);order.append(ident);boxes[ident]=box
        occupied=[];placements={}
        siblings=children[ident]
        # Large components get first placement; drawing order stays as proposed.
        for child in sorted(siblings,key=lambda c:-(c['width']*c['height'])):
            placed=_place(box,n['frame'],child,occupied)
            if placed is None:_error('CONTAINMENT_LAYOUT_UNSATISFIED',paths[child['id']])
            occupied.append(placed);placements[child['id']]=placed
        for child in siblings:visit(child,placements[child['id']],depth+1)
    visit(root,root_box,0)
    if len(visited)!=len(nodes):_error('DISCONNECTED_OR_CYCLIC_OBJECTS','visual.objects')
    shapes=[]
    detail_adjustments=[]
    for ident in order:
        n=by_id[ident];box=boxes[ident];x,y,w,h=box
        if n['frame']!='none':shapes.append([n['frame'],x,y,w,h,n['color']])
        for part_index,row in enumerate(parts[ident]):
            projected=_project(row,box)
            if projected[0] in ('ellipse','rect') and min(projected[3:5])<1:
                original=projected
                projected,factor=_resolve_subunit_detail(projected,box)
                if factor is None:
                    _error('LOCAL_DETAIL_TOO_SMALL',paths[ident]+'.parts['+str(part_index)+']')
                detail_adjustments.append({'object_id':ident,'part_index':part_index,
                    'original_dimensions':original[3:5],'rendered_dimensions':projected[3:5],
                    'scale_factor':factor,'policy':'MINIMUM_SYMBOLIC_MARK'})
            shapes.append(projected)
        if n['frame']=='none' and not parts[ident] and not children[ident]:
            _error('EMPTY_OBJECT',paths[ident])
    # Attach labels by object ID; never infer which nearby shape they mean.
    # Rail positions are separated, even if component centers are adjacent.
    annotations=[]
    for side in ('left','right'):
        chosen=[ident for ident in order if by_id[ident]['label'].strip()
                and ('left' if boxes[ident][0]+boxes[ident][2]/2<=500 else 'right')==side]
        chosen.sort(key=lambda ident:boxes[ident][1]+boxes[ident][3]/2)
        for i,ident in enumerate(chosen):
            bx,by,bw,bh=boxes[ident];label=by_id[ident]['label'].strip()
            # 48 characters at most; wrap into bounded rail rows.
            lines=textwrap.wrap(label,width=19,break_long_words=True,break_on_hyphens=False)
            if len(lines)>3:_error('ANNOTATION_TOO_LONG',paths[ident]+'.label')
            yy=50+(i+.5)*600/max(1,len(chosen))
            xx=110 if side=='left' else 890
            target_x=bx if side=='left' else bx+bw
            target_y=by+bh/2
            end_x=212 if side=='left' else 788
            shapes.append(['line',target_x,target_y,end_x,yy,'gray'])
            for j,line in enumerate(lines):
                shapes.append(['text',xx,yy+(j-(len(lines)-1)/2)*19,line,'ink',14])
            annotations.append({'object_id':ident,'anchor':[target_x,target_y],
                                'label_center':[xx,yy],'side':side})
    if len(shapes)>MAX_SHAPES:_error('SHAPE_COUNT','visual.objects')
    spec=validate_visual({'version':1,'type':'scene','title':draft.get('title'),'shapes':shapes})
    audit=audit_scene(spec)
    graph={'version':1,'kind':'conceptual_assembly','provenance':'MODEL_GENERATED',
           'objects':[{'id':ident,'parent':by_id[ident]['parent'],'label':by_id[ident]['label'],
                       'frame':by_id[ident]['frame'],'color':by_id[ident]['color'],
                       'box':list(boxes[ident]),'parts':parts[ident]} for ident in order],
           'annotations':annotations,'detail_adjustments':detail_adjustments,'declared_containment_checked':True,
           'sibling_boxes_disjoint':True,'conceptual_fidelity_verified':False,
           'label_layout_clear':not audit['label_collision_pairs'] and not audit['label_margin_violations'],
           'annotation_crossings_checked':False}
    return spec,graph
