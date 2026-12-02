"""DOM-guided OCR on a native viewport snapshot; no LLM, no actuation."""
import io
import json
import math
import time
import unicodedata
from PIL import Image

MAX_REGIONS=8
MAX_OCR_PIXELS=921600
MAX_ROWS=80
# Geometry only: no form values or arbitrary script. Coordinates in viewport CSS px.
LAYOUT_SCRIPT=r"""(()=>{
 const v=window.visualViewport;
 const out={url:location.href,viewport:[innerWidth,innerHeight],scroll:[scrollX,scrollY],
   dpr:devicePixelRatio,visual:[v?.offsetLeft||0,v?.offsetTop||0,v?.scale||1],
   text:[],visual_regions:[],truncated:false};
 const root=document.body;if(!root)return out;
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT);
 const excluded='script,style,noscript,template,form,input,textarea,select,[contenteditable=true],[hidden],[aria-hidden=true]';
 function rect(r){const a=[Math.max(0,r.left),Math.max(0,r.top),Math.min(innerWidth,r.right),Math.min(innerHeight,r.bottom)];
   return a[2]>a[0]&&a[3]>a[1]?a.map(x=>Math.round(x*10)/10):null;}
 let n,count=0;
 while(n=walker.nextNode()){
   if(++count>20000){out.truncated=true;break;}
   const e=n.nodeType===3?n.parentElement:n;
   if(!e||e.closest(excluded))continue;
   const s=getComputedStyle(e);
   if(s.visibility!=='visible'||s.display==='none'||s.opacity==='0')continue;
   if(n.nodeType===3&&n.nodeValue.trim()){
     const r=document.createRange();r.selectNodeContents(n);
     for(const box of r.getClientRects()){
       const b=rect(box);if(!b)continue;
       if(out.text.length>=600){out.truncated=true;break;}
       out.text.push({rect:b,text:n.nodeValue.trim().slice(0,240)});
     }
   }else if(n.nodeType===1&&/^(IMG|CANVAS|SVG|VIDEO|IFRAME|OBJECT|EMBED)$/.test(n.tagName)){
     const b=rect(n.getBoundingClientRect());
     if(b&&out.visual_regions.length<80)out.visual_regions.push({rect:b,kind:n.tagName});
     else if(b)out.truncated=true;
   }
 }
 return out;
})()"""

def _numbers(v,n):
    return isinstance(v,list) and len(v)==n and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e8 for x in v)

def parse_layout(raw,url):
    if not isinstance(raw,str) or len(raw)>500000:raise ValueError('Geometria inválida.')
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get('url')!=url or not _numbers(d.get('viewport'),2) or not _numbers(d.get('scroll'),2) or not _numbers(d.get('visual'),3):
        raise ValueError('Identidade ou viewport inválido.')
    w,h=d['viewport'];dpr=d.get('dpr')
    if not 24<=w<=8192 or not 24<=h<=8192 or type(dpr) not in (int,float) or not .25<=dpr<=8 or d['visual']!=[0,0,1]:
        raise ValueError('Viewport ampliado ou geometria não suportada.')
    for key,limit in [('text',600),('visual_regions',80)]:
        rows=d.get(key)
        if not isinstance(rows,list) or len(rows)>limit:raise ValueError('Regiões inválidas.')
        for row in rows:
            if not isinstance(row,dict) or not _numbers(row.get('rect'),4):raise ValueError('Caixa inválida.')
            x,y,r,b=row['rect']
            if not 0<=x<r<=w+.1 or not 0<=y<b<=h+.1:raise ValueError('Caixa fora do viewport.')
            if key=='text' and (not isinstance(row.get('text'),str) or len(row['text'])>240):raise ValueError('Texto inválido.')
            if key=='visual_regions' and row.get('kind') not in ('IMG','CANVAS','SVG','VIDEO','IFRAME','OBJECT','EMBED'):raise ValueError('Tipo inválido.')
    return {key:d[key] for key in ('url','viewport','scroll','dpr','visual','text','visual_regions')}|{'truncated':d.get('truncated') is True}

def pixel_rect(rect,layout,size):
    w,h=size;cw,ch=layout['viewport']
    sx,sy=w/cw,h/ch
    if abs(sx-sy)>max(sx,sy)*.05:raise ValueError('Escalas CSS/pixel incompatíveis.')
    return (max(0,math.floor(rect[0]*sx)),max(0,math.floor(rect[1]*sy)),min(w,math.ceil(rect[2]*sx)),min(h,math.ceil(rect[3]*sy)))

def area(r):return max(0,r[2]-r[0])*max(0,r[3]-r[1])
def overlap(a,b):return area((max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])))

def _fold(s):return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c)).split())

def duplicate_dom_text(box,text,dom):
    """Match nearby text, including phrases split across inline DOM nodes.
    Do not discard an OCR line just because a short substring matches.
    """
    import re
    def words(value):
        return re.findall(r'\w+',_fold(value))
    wanted=words(text)
    if not wanted:return False
    nearby=[r for r in dom if area(r['rect']) and
            overlap(box,r['rect'])>=.45*min(area(box),area(r['rect']))]
    nearby.sort(key=lambda r:(r['rect'][1]//max(1,(box[3]-box[1])//2),r['rect'][0]))
    parts=[words(r['text']) for r in nearby]
    combined=[w for part in parts for w in part]
    def contains(seq):
        return any(seq[i:i+len(wanted)]==wanted for i in range(len(seq)-len(wanted)+1))
    return any(contains(part) for part in parts) or contains(combined)

def plan_regions(layout,size):
    # Prioritize explicit visual-only boxes, not full-page OCR. If no visual
    # box and no usable text, sample viewport tiles. No claim of full coverage.
    w,h=size
    dom=[{'rect':pixel_rect(r['rect'],layout,size),'text':r['text']} for r in layout['text']]
    candidates=[(pixel_rect(r['rect'],layout,size),r['kind']) for r in layout['visual_regions']]
    if not candidates and not dom:candidates=[((0,0,w,h),'UNKNOWN')]
    tiles=[]
    for box,kind in candidates:
        if area(box)<576:continue
        x,y,r,b=box
        for yy in range(y,b,180):
            for xx in range(x,r,640):
                t=(xx,yy,min(xx+640,r),min(yy+180,b))
                if area(t)>=576:tiles.append((t,kind))
    # Round-robin spatial ordering of bounded candidates; dedup nearly identical crops.
    chosen=[];used=0
    for t,kind in tiles:
        if len(chosen)>=MAX_REGIONS:break
        if any(overlap(t,q['rect'])>=.85*min(area(t),area(q['rect'])) for q in chosen):continue
        if used+area(t)>MAX_OCR_PIXELS:continue
        chosen.append({'rect':t,'kind':kind});used+=area(t)
    return dom,chosen

def fuse_snapshot(snapshot,layout,ocr,*,cancelled=lambda:False,clock=time.monotonic,deadline_seconds=20):
    size=(snapshot['width'],snapshot['height'])
    dom,regions=plan_regions(layout,size)
    start=clock();rows=[];seen=set();calls=0;pixels=0;duplicates=0;failed=False
    with Image.open(io.BytesIO(snapshot['png'])) as im:
        if im.size!=size:raise ValueError('Imagem incompatível.')
        for region in regions:
            if cancelled():return {'status':'CANCELLED'}
            if clock()-start>=deadline_seconds:failed=True;break
            x,y,r,b=region['rect'];calls+=1;pixels+=area(region['rect'])
            try:detected=ocr(im.crop(region['rect']))
            except Exception:failed=True;break
            if cancelled():return {'status':'CANCELLED'}
            if not isinstance(detected,list):failed=True;break
            for d in detected:
                try:
                    text=d['texto'].strip();cx,cy,cw,ch=(d[z] for z in ('x','y','w','h'));conf=d['confianca']
                    if not text or type(conf) not in (int,float) or not .65<=conf<=1 or any(type(z) is not int for z in (cx,cy,cw,ch)) or not (0<=cx<cx+cw<=r-x and 0<=cy<cy+ch<=b-y):continue
                    box=(x+cx,y+cy,x+cx+cw,y+cy+ch);norm=_fold(text)
                    if not norm:continue
                    if duplicate_dom_text(box,text,dom):
                        duplicates+=1;continue
                    key=(box,norm)
                    if key in seen or any(_fold(r['text'])==norm and overlap(box,r['rect'])>=.65*min(area(box),area(r['rect'])) for r in rows) or len(rows)>=MAX_ROWS:continue
                    seen.add(key);rows.append({'text':text[:240],'rect':box,'confidence':conf,'source':'OCR'})
                except (KeyError,TypeError,AttributeError,ValueError):continue
    return {'status':'PARTIAL' if failed else 'OBSERVED_SAMPLE' if rows or dom else 'EMPTY_SAMPLE',
        'capture_id':snapshot['capture_id'],'dom_count':len(dom),'ocr_calls':calls,'ocr_pixels':pixels,
        'ocr_rows':rows,'duplicates':duplicates,'regions':regions,'width':size[0],'height':size[1],
        'elapsed_ms':round((clock()-start)*1000),'sampled_only':True,'layout_truncated':layout['truncated'],
        'uia_status':'NOT_INTEGRATED','inference_calls':0,'action_authorized':False}
