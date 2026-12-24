"""Bounded CPU polygon evidence, not object identity or action."""
from functools import lru_cache


def shape_candidates(gray, *, outlines=False, edges=None):
    import cv2
    import numpy as np
    h,w=gray.shape
    if min(h,w)<16:return []
    edge=cv2.Canny(gray,45,120) if edges is None else edges
    contours,_=cv2.findContours(edge,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    candidates=[]
    for contour in sorted(contours,key=cv2.contourArea,reverse=True)[:256]:
        area=cv2.contourArea(contour)
        if not 80<=area<=w*h*.85:continue
        length=cv2.arcLength(contour,True)
        if length<=0:continue
        poly=cv2.approxPolyDP(contour,.025*length,True)
        if not cv2.isContourConvex(poly):continue
        pts=poly.reshape(-1,2).astype(float)
        if len(pts)==3:kind='triangle'
        elif len(pts)==4:
            edges=np.roll(pts,-1,axis=0)-pts
            norms=np.linalg.norm(edges,axis=1)
            if min(norms)<8:continue
            cos=np.abs(np.sum(edges*np.roll(edges,-1,axis=0),axis=1)/(norms*np.roll(norms,-1)))
            if max(cos)>.24:continue
            kind='square' if max(norms)/min(norms)<=1.2 else 'rectangle'
        elif len(pts)>=5 and 4*np.pi*area/(length*length)>=.82:kind='round'
        else:continue
        x,y,bw,bh=cv2.boundingRect(poly)
        if x<=1 or y<=1 or x+bw>=w-1 or y+bh>=h-1:continue
        box=[x,y,x+bw,y+bh]
        if any(all(abs(a-b)<=5 for a,b in zip(box,r['_px'])) for r in candidates):continue
        candidates.append({'kind':kind,'box':[round(x/w,4),round(y/h,4),round((x+bw)/w,4),round((y+bh)/h,4)],'_px':box})
        if outlines:
            # Preserve measured vertices, including non-rectangular outlines.
            candidates[-1]['outline']=[[round(float(u/w),4),round(float(v/h),4)] for u,v in pts]
        if len(candidates)>=(24 if outlines else 16):break
    return [{k:v for k,v in r.items() if k!='_px'} for r in candidates]


def _components(mask, *, limit=48):
    """Bounded 8-connected horizontal runs for flat drawings, including hollow strokes."""
    import numpy as np
    y,x=np.nonzero(np.diff(np.pad(mask,((0,0),(1,1))),axis=1))
    if not len(y) or len(y)>(12000 if limit==48 else 60000):return []
    parent=list(range(len(y)//2))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    runs=list(zip(y[::2].tolist(),x[::2].tolist(),x[1::2].tolist()))
    start=0
    for i,(v,l,r) in enumerate(runs):
        while start<i and (runs[start][0]<v-1 or (runs[start][0]==v-1 and runs[start][2]<l)):
            start+=1
        j=start
        while j<i and runs[j][0]==v-1 and runs[j][1]<=r:
            parent[root(j)]=root(i)
            j+=1
    boxes={}
    for i,(v,l,r) in enumerate(runs):
        k=root(i)
        a,b,c,d=boxes.get(k,(l,v,r,v+1))
        boxes[k]=(min(a,l),b,max(c,r),v+1)
    return sorted(boxes.values(),key=lambda q:(q[2]-q[0])*(q[3]-q[1]),reverse=True)[:limit]


def drawing_shapes(rgb, *, outlines=False):
    """Fit the outer spans, not the area of the ink. Handles filled and outlined shapes."""
    import numpy as np
    h,w=rgb.shape[:2]
    if min(h,w)<20:return []
    red,green,blue=rgb[:,:,0],rgb[:,:,1],rgb[:,:,2]
    high=np.maximum(np.maximum(red,green),blue)
    low=np.minimum(np.minimum(red,green),blue)
    ink=(high<135)|((high-low)>=65)
    rows=[]
    components=_components(ink)
    for l,t,r,b in components:
        a,d=r-l,b-t
        if min(a,d)<max(14,min(w,h)*.055) or l<1 or t<1 or r>=w or b>=h:continue
        if d<h*.14 and sum(1 for x,y,u,v in components if .55*d<=v-y<=1.5*d
                and abs(v-b)<.25*d and max(x-r,l-u)<=1.4*d)>=3:
            continue  # short, aligned glyph runs
        cut=ink[t:b,l:r]
        left=cut.argmax(1)
        right=a-1-cut[:,::-1].argmax(1)
        v=(np.arange(d)+.5)*2/d-1
        expected=(1-np.sqrt(1-v*v))*a/2
        # A rectangular outline needs all four sides, not just two parallel lines.
        border=max(1,round(min(a,d)*.06))
        rect=all(np.mean(edge.any(axis=0))>.92 for edge in
                 (cut[:border],cut[-border:],cut[:,:border].T,cut[:,-border:].T))
        if rect:
            kind='square' if .87<=a/d<=1.15 else 'rectangle'
        elif (.78<=a/d<=1.28 and
              max(np.mean(abs(left-expected)),np.mean(abs(a-1-right-expected)))<=max(1.4,a*.042)
              and np.mean(right-left+1)<.86*a):
            kind='round'
        else:continue
        # Prefer the interior of the ink over white anti-aliasing at the edge.
        pixels=rgb[t:b,l:r][cut]
        if not len(pixels):continue
        intensity=pixels.min(axis=1)
        samples=pixels[intensity<=np.median(intensity)]
        color=np.median(samples,axis=0).astype(int)
        row={'kind':kind,'box':[l/w,t/h,r/w,b/h],'rgb':color.tolist()}
        if outlines:
            steps=np.linspace(0,d-1,min(20,d)).astype(int)
            row['outline']=[[float(l+side[j])/w,float(t+j)/h] for side,indices in
                            ((left,steps),(right,steps[::-1])) for j in indices]
        rows.append(row)
        if len(rows)>=16:break
    return rows


def merge_drawings(shapes,drawings,limit=24):
    result=list(shapes)
    for row in drawings:
        x,y,r,b=row['box']
        match=next((s for s in result if all(abs(a-c)<max(.009,min(r-x,b-y)*.09)
                   for a,c in zip(s['box'],row['box']))),None)
        if match is not None:match.update(row)
        else:
            if len(result)>=limit:
                replace=next((i for i in reversed(range(len(result))) if 'rgb' not in result[i]),None)
                if replace is None:continue
                result.pop(replace)
            result.append(row)
    return result


def _icon_mask(mask):
    import numpy as np
    from PIL import Image
    image=Image.fromarray(mask.astype('uint8')*255)
    return np.asarray(image.resize((24,24),Image.Resampling.BOX))>=110


@lru_cache(maxsize=1)
def _icon_library():
    """Simple stroke models. No fonts, screenshots or downloaded icon packs."""
    from PIL import Image,ImageDraw
    import numpy as np
    names=[];masks=[]
    for width in (1,2,3,4):
        for kind in ('lupa','zoom','menos','lixeira','cesto','enviar','aviao','seta','corrente','elos'):
            im=Image.new('L',(24,24))
            d=ImageDraw.Draw(im)
            def stroke(*points):d.line(points,fill=255,width=width,joint='curve')
            if kind in ('lupa','zoom','menos'):
                d.ellipse((1,1,17,17),outline=255,width=width)
                stroke((15,15),(22,22))
                if kind!='lupa':stroke((5,9),(13,9))
                if kind=='zoom':stroke((9,5),(9,13))
            if kind in ('lixeira','cesto'):
                stroke((2,5),(22,5))
                stroke((8,4),(8,2),(16,2),(16,4))
                stroke((5,7),(6,21),(18,21),(19,7))
                if kind=='lixeira':
                    for x in (10,14):stroke((x,9),(x,18))
            if kind=='enviar':
                stroke((2,2),(22,12),(2,22),(5,12),(2,2))
                stroke((5,12),(20,12))
            if kind=='aviao':
                stroke((1,10),(22,2),(14,22),(10,14),(1,10))
                stroke((10,14),(22,2))
            if kind=='seta':stroke((3,11),(12,2),(21,11));stroke((12,2),(12,22))
            if kind in ('corrente','elos'):
                stroke((10,7),(6,7),(2,10),(2,14),(6,17),(10,17))
                stroke((14,7),(18,7),(22,10),(22,14),(18,17),(14,17))
                stroke((7,12),(17,12))
                if kind=='elos':im=im.rotate(45,expand=True)
            mask=_icon_mask(np.asarray(im.crop(im.getbbox()))>0)
            names.append(kind)
            masks.append(mask)
    bank=np.array(masks)
    bank.setflags(write=False)
    return tuple(names),bank


def _icon_fit(mask,bank):
    import numpy as np
    names,patterns=bank
    m=_icon_mask(mask)
    scores=2*(m & patterns).sum((1,2))/(m.sum()+patterns.sum((1,2)))
    best=int(scores.argmax())
    name=names[best]
    h,w=mask.shape
    # Closed envelope with diagonal flaps. A mailbox and a send action can share it.
    if 1<=w/h<=1.6 and m[:4].sum(1).max()>=17 and m[-4:].sum(1).max()>=17:
        if (m[:,-4:].sum(0).max()>=20 and m[9:15,9:15].any()
                and m[4:10,3:10].any() and m[4:10,14:21].any()
                and m[15:21,14:21].any() and m[15:21,3:10].any()
                and m[3:8,10:14].mean()<.3 and m[16:21,10:14].mean()<.3):
            return 'envelope',.84
    # Ring at upper left with a diagonal handle. Interior marks suggest zoom.
    if .82<w/h<1.22 and m[21:,21:].any() and m[:8,19:].sum()<=10 and m[19:,:8].sum()<=10:
        if (m[0:5,6:13].any() and m[6:13,0:5].any() and m[14:21,6:13].any()
                and m[6:13,14:21].any() and m[15:20,15:20].any()
                and m[:4,:4].sum()<7 and m[4:14,4:14].mean()<.62):
            return ('zoom' if m[6:13,6:13].sum()>=6 else 'lupa'),.91
    if name!='corrente' and not .61<w/h<1.42:return None
    if name=='corrente' and not 1.45<w/h<3.1:return None
    if scores[best]<(.63 if name in ('lupa','zoom','menos','seta','cesto') else .69):return None
    if name in ('lupa','zoom','menos'):
        if not m[21:,21:].any() or m[18:,:8].sum()>10 or m[:8,19:].sum()>10:return None
        name='zoom' if m[7:13,7:13].sum()>=5 else 'lupa'
    if name=='elos' and (m!=m[::-1,::-1]).mean()>.18:return None
    if name=='seta' and (m[-5:,9:15].mean()<.28 or not m[3:9,:8].any() or not m[3:9,16:].any()):return None
    if name=='seta' and (m[:4,:5].any() or m[18:,:7].any() or m[18:,17:].any()):return None
    if name in ('cesto','lixeira'):
        if m[11:,:3].mean()>.3 or m[11:,-3:].mean()>.3 or m[:3].mean()>.65:return None
        if not (m[:8].sum(axis=1).max()>=19 and m[-5:].sum(axis=1).max()>=11):return None
        name='lixeira'
    return name,float(scores[best])


def _ambiguous_rows(ink):
    """Three aligned bands may instead be list entries or a stack of layers."""
    import numpy as np
    rows=np.flatnonzero(ink.any(axis=1))
    groups=np.split(rows,np.flatnonzero(np.diff(rows)>1)+1)
    if len(groups)!=3:return False
    width=ink.shape[1]
    if width<8:return False
    split=slanted=0
    for group in groups:
        band=ink[group]
        columns=np.flatnonzero(band.any(axis=0))
        if (np.diff(columns)>max(1,width*.05)).any():split+=1
        if len(group)>=3:
            first,last=(np.flatnonzero(row).mean() for row in (band[0],band[-1]))
            if abs(first-last)>max(1,width*.09):slanted+=1
    return split==3 or slanted==3


def symbol_candidates(frame):
    """Bounded, polarity-independent hypotheses in normalized crop coordinates."""
    import numpy as np
    from PIL import Image
    thumb=frame.convert('L')
    thumb.thumbnail((1440,960),Image.Resampling.LANCZOS)
    pixels=np.asarray(thumb)
    h,w=pixels.shape
    found=[]
    bank=_icon_library()
    def emit(label,box,score):
        l,t,r,b=box
        pad=max(2,min(5,max(r-l,b-t)//6))
        outer=mask[max(t-pad,0):b+pad,max(0,l-pad):r+pad]
        ring=outer.size-(r-l)*(b-t)
        if ring and int(outer.sum())-int(mask[t:b,l:r].sum())>ring*.16:return
        found.append((score,label,(l/w,t/h,r/w,b/h)))
    def union(boxes):
        return tuple(op(c) for op,c in zip((min,min,max,max),zip(*boxes)))
    for mask in (pixels<170,pixels>155):
        boxes=[q for q in _components(mask,limit=384) if 1<=q[2]-q[0]<=110 and 1<=q[3]-q[1]<=110]
        bars=[];dots=[]
        for box in boxes:
            l,t,r,b=box
            a,z=r-l,b-t
            fill=mask[t:b,l:r].mean()
            if a>=8 and a>=3*z and fill>.65:bars.append(box)
            if 2<=a<=18 and .65<=a/z<=1.52 and fill>=.56:dots.append(box)
        for parts,axis,label in ((bars,1,'barras'),(dots,0,'pontos_h'),(dots,1,'pontos_v')):
            parts=sorted(parts,key=lambda p:p[axis])
            for j,p in enumerate(parts):
                a,z=p[2]-p[0],p[3]-p[1]
                aligned=[p]
                for q in parts[j+1:]:
                    if q[axis]-p[axis]>max(a,z)*6:break
                    if (abs(q[1-axis]-p[1-axis])<=max(1,min(a,z)*.28)
                            and abs(q[2]-q[0]-a)<=max(1,a*.18) and abs(q[3]-q[1]-z)<=max(1,z*.18)):
                        aligned.append(q)
                        if len(aligned)==3:break
                if len(aligned)!=3:continue
                _,q,u=aligned
                step=q[axis]-p[axis]
                if abs(u[axis]-q[axis]-step)>max(1.01,step*.18):continue
                if label=='barras':
                    if not max(z+1,a*.18)<=step<=a*.55:continue
                elif not 1.3*max(a,z)<=step<=3.1*max(a,z):continue
                box=union(aligned)
                l,t,r,b=box
                if label!='barras' and any(abs(k[1-axis]-p[1-axis])<=1 and
                        min(abs(k[axis]-p[axis]+step),abs(k[axis]-u[axis]-step))<=1 for k in parts):continue
                if mask[t:b,l:r].sum()>sum(mask[y:v,x:k].sum() for x,y,k,v in aligned)*1.08:continue
                if label in ('barras','pontos_v'):
                    # Check adjacent aligned marks without including the next toolbar icon.
                    reach=step if label=='barras' else step*3
                    if _ambiguous_rows(mask[t:b,max(0,l-reach):min(w,r+reach)]):continue
                    if label=='barras' and _ambiguous_rows(mask[t:b,l:r]):continue
                emit(label,box,.98)
        # A chain can consist of disjoint, opposing C-shaped ends.
        for l,t,r,b in boxes:
            a,z=r-l,b-t
            if not 6<=z<=50 or not .55<=a/z<=1.4:continue
            for x,y,u,v in boxes:
                if not (r<x<=r+z and abs(y-t)<=1 and abs(v-b)<=1 and abs(u-x-a)<=2):continue
                if not 1.7<=(u-l)/z<=3.2:continue
                left,right=mask[t:b,l:r],mask[y:v,x:u]
                mid=mask[t+z//3:b-z//3,r:x]
                if (left[:,0:2].sum()>=z*.4 and right[:,-2:].sum()>=z*.4
                        and left[:2,-2:].any() and left[-2:,-2:].any()
                        and right[:2,:2].any() and right[-2:,:2].any()
                        and mid.size and mid.mean()>.18
                        and not left[z//3:b-t-z//3,-1].any() and not right[z//3:z-z//3,0].any()):
                    emit('corrente',(l,min(t,y),u,max(b,v)),.88)
        proposals=set()
        for box in boxes:
            l,t,r,b=box
            a,z=r-l,b-t
            if min(a,z)<9 or not .48<=a/z<=2.9:continue
            proposals.add(box)
            if a>z*1.45:continue
            near=[q for q in boxes if q!=box and l-a*.4<=q[0] and q[2]<=r+a*.4
                  and t-z*.7<=q[1] and q[3]<=t+1]
            if near:proposals.add(union([box,*near]))
        for box in sorted(proposals)[:240]:
            l,t,r,b=box
            tile=mask[t:b,l:r]
            if not .065<tile.mean()<.83:continue
            if sum(tile[y,x] for x,y in ((0,0),(-1,0),(0,-1),(-1,-1)))>=3:continue
            if tile[0].all() and tile[-1].all():continue
            fit=_icon_fit(tile,bank)
            if fit:emit(fit[0],box,fit[1])
    results=[]
    for _,kind,box in sorted(found,reverse=True):
        l,t,r,b=box
        if any(x<=(l+r)/2<=u and y<=(t+b)/2<=v for x,y,u,v in (row['box'] for row in results)):continue
        results.append(dict(kind=kind,box=box))
        if len(results)==24:break
    return sorted(results,key=lambda item:(round(item['box'][1]*10),item['box'][0]))
