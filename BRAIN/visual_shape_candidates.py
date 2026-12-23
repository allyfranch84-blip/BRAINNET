"""Bounded CPU polygon evidence, not object identity or action."""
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


def _components(mask):
    """Bounded 8-connected horizontal runs for flat drawings, including hollow strokes."""
    import numpy as np
    y,x=np.nonzero(np.diff(np.pad(mask,((0,0),(1,1))),axis=1))
    if not len(y) or len(y)>12000:return []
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
    return sorted(boxes.values(),key=lambda q:(q[2]-q[0])*(q[3]-q[1]),reverse=True)[:48]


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
