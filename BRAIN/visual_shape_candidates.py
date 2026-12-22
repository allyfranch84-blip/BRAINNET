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
