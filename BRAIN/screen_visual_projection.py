"""Project observed OCR rectangles, never fabricate window or pixel content."""
def render_sample(sample,rect,number):
    from visual_scene import validate_scene
    if not isinstance(sample,dict) or sample.get('status') not in ('OBSERVED_SAMPLE','PARTIAL'):return None
    if not isinstance(rect,(tuple,list)) or len(rect)!=4 or any(type(v) is not int for v in rect):return None
    l,t,r,b=rect
    if r<=l or b<=t or type(number) is not int or not 1<=number<=99:return None
    rows=sample.get('rows')
    if not isinstance(rows,list) or not rows:return None
    scale=min(960/(r-l),660/(b-t))
    width,height=(r-l)*scale,(b-t)*scale
    x0,y0=(1000-width)/2,(700-height)/2
    shapes=[['rect',x0,y0,width,height,'none']]
    for row in rows[:62]:
        box=row.get('rect') if isinstance(row,dict) else None
        if not isinstance(box,(tuple,list)) or len(box)!=4 or any(type(v) is not int for v in box):continue
        x,y,a,z=box
        if not(l<=x<a<=r and t<=y<z<=b):continue
        w,h=(a-x)*scale,(z-y)*scale
        if w<1 or h<1:continue
        shapes.append(['rect',x0+(x-l)*scale,y0+(y-t)*scale,w,h,'gray'])
    if len(shapes)==1:return None
    return validate_scene({'version':1,'type':'scene','title':'DISPLAY'+str(number)+' — regiões OCR observadas','shapes':shapes})
