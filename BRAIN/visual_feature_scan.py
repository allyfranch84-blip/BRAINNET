"""CPU features of a single authorized RGB frame; no capture, LLM or memory I/O.
Geometric regions and Fourier magnitude are evidence, never object identities.
"""
import math
import time

def validate_map(data):
    from visual_representation import label
    if not isinstance(data,dict) or data.get('type')!='perceptual_map' or type(data.get('version')) is not int or data['version']!=1:
        raise ValueError('invalid pixel map')
    cols,rows=data.get('cols'),data.get('rows')
    if type(cols) is not int or type(rows) is not int or not 2<=cols<=48 or not 2<=rows<=48:
        raise ValueError('invalid pixel map dimensions')
    out={'version':1,'type':'perceptual_map','title':label(data.get('title')),'cols':cols,'rows':rows}
    for key,n in (('color',cols*rows*6),('contrast',cols*rows*2),('edges',cols*rows*2),('spectrum',24*24*2)):
        value=data.get(key)
        if not isinstance(value,str) or len(value)!=n or any(c not in '0123456789abcdef' for c in value):
            raise ValueError('invalid pixel map channel')
        out[key]=value
    return out

def scan_frame(frame,number):
    import cv2
    import numpy as np
    from PIL import Image
    started=time.perf_counter()
    if type(number) is not int or not 1<=number<=99 or not isinstance(frame,Image.Image) or not 0<frame.width*frame.height<=8400000:
        raise ValueError('invalid frame')
    # Low-resolution sample with same aspect. Full screenshot never serialized.
    reduced=frame.convert('RGB')
    reduced.thumbnail((384,384),Image.Resampling.BOX)
    if min(reduced.size)<2:raise ValueError('frame too small')
    rgb=np.asarray(reduced)
    h,w=rgb.shape[:2]
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    contrast=cv2.createCLAHE(clipLimit=2.0,tileGridSize=(8,8)).apply(gray)
    edges=cv2.Canny(gray,45,120)
    # Close nearby edge pixels before extracting bounded contour regions.
    joined=cv2.morphologyEx(edges,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    contours,_=cv2.findContours(joined,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    boxes=[]
    for contour in contours:
        x,y,bw,bh=cv2.boundingRect(contour)
        if bw>=4 and bh>=4 and bw*bh>=32:
            boxes.append((x,y,bw,bh))
    boxes.sort(key=lambda b:(-b[2]*b[3],b[1],b[0]))
    geometry=[{'box':[round(x/w,3),round(y/h,3),round((x+bw)/w,3),round((y+bh)/h,3)],
               'aspect':round(bw/bh,2),'kind':'edge_region'} for x,y,bw,bh in boxes[:12]]
    from visual_shape_candidates import shape_candidates
    shapes=shape_candidates(gray)
    # Preserve coordinate axes and use a window to suppress boundary leakage.
    # Radial bins refer to cycles across the resampled image axes, not Hz.
    field=cv2.resize(gray,(64,64),interpolation=cv2.INTER_AREA).astype(np.float32)
    field-=field.mean()
    field*=np.outer(np.hanning(64),np.hanning(64))
    power=np.abs(np.fft.fftshift(np.fft.fft2(field)))**2
    power[32,32]=0
    yy,xx=np.indices(power.shape)
    radius=np.hypot(xx-32,yy-32)
    total=float(power.sum())
    radial=[float(power[m].sum()/total) for m in (radius<5,(radius>=5)&(radius<16),radius>=16)] if total>1e-9 else [0.,0.,0.]
    log=np.log1p(power)
    spectral=cv2.resize(log,(24,24),interpolation=cv2.INTER_AREA)
    spectral=np.rint(255*spectral/max(float(spectral.max()),1e-9)).astype(np.uint8)
    cols=max(2,round(48*w/max(w,h)));rows=max(2,round(48*h/max(w,h)))
    def resize(a):return cv2.resize(a,(cols,rows),interpolation=cv2.INTER_AREA)
    # Deliberately coarse, quantized display fields; cannot reconstruct original.
    color=(resize(rgb)//16*16).astype(np.uint8)
    c=resize(contrast).astype(np.uint8)
    e=resize(edges).astype(np.uint8)
    visual=validate_map({'version':1,'type':'perceptual_map','title':'DISPLAY'+str(number)+' — abstração de pixels',
                'cols':cols,'rows':rows,'color':color.tobytes().hex(),'contrast':c.tobytes().hex(),
                'edges':e.tobytes().hex(),'spectrum':spectral.tobytes().hex()})
    summary={'schema':'brainnet.pixel_features.v1','source':'CPU_SINGLE_FRAME','sample_size':[w,h],
             'edge_density':round(float(np.count_nonzero(edges)/edges.size),4),'edge_regions':len(boxes),
             'regions':geometry,'shape_candidates':shapes,'radial_power':[round(v,5) for v in radial],
             'spectral_energy_present':total>1e-9,'semantic_verified':False,'action_authorized':False,
             'model_calls':0,'processing_ms':round((time.perf_counter()-started)*1000,2)}
    return {'visual':visual,'summary':summary}
