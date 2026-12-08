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
   text:[],visual_regions:[],controls:[],scroll_regions:[],truncated:false};
 const root=document.body;if(!root)return out;
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT);
 const excluded='script,style,noscript,template,form,input,textarea,select,[contenteditable=true],[hidden],[aria-hidden=true]';
 function rect(r){const a=[Math.max(0,r.left),Math.max(0,r.top),Math.min(innerWidth,r.right),Math.min(innerHeight,r.bottom)];
   return a[2]>a[0]&&a[3]>a[1]?a.map(x=>Math.round(x*10)/10):null;}
 const selection=window.getSelection();
 const selectedRange=selection&&!selection.isCollapsed&&selection.rangeCount?selection.getRangeAt(0):null;
 let n,count=0;
 while(n=walker.nextNode()){
   if(++count>20000){out.truncated=true;break;}
   const e=n.nodeType===3?n.parentElement:n;
   if(!e)continue;
   // Inspect control geometry, never input values or editable content.
   if(n.nodeType===1){
     const b=rect(e.getBoundingClientRect());
     if(b){
       const tag=e.tagName,explicit=e.getAttribute('role')||'';
       const type=(e.getAttribute('type')||'text').toLowerCase();
       const role=['button','link','textbox','searchbox','combobox','checkbox','radio','slider','tab','menuitem'].includes(explicit)?explicit:
         tag==='BUTTON'?'button':tag==='A'&&e.hasAttribute('href')?'link':
         tag==='TEXTAREA'||e.isContentEditable?'textbox':tag==='SELECT'?'combobox':
         tag==='INPUT'&&['button','submit','reset'].includes(type)?'button':
         tag==='INPUT'&&['checkbox','radio','range'].includes(type)?({checkbox:'checkbox',radio:'radio',range:'slider'})[type]:
         tag==='INPUT'&&!['hidden','password','file'].includes(type)?'textbox':'';
       const cs=getComputedStyle(e);
       if(role&&cs.visibility==='visible'&&cs.display!=='none'&&cs.opacity!=='0'&&
          !e.closest('[hidden],[aria-hidden=true]')&&!(tag==='INPUT'&&['password','file','hidden'].includes(type))){
         if(out.controls.length<80){
           const cx=(b[0]+b[2])/2,cy=(b[1]+b[3])/2,hit=document.elementFromPoint(cx,cy);
           const name=(e.getAttribute('aria-label')||e.getAttribute('title')||
             (role==='button'||role==='link'?e.textContent:'')||e.getAttribute('placeholder')||'').trim().slice(0,100);
           out.controls.push({rect:b,role,name,center_hit:!!hit&&(hit===e||e.contains(hit)),
             enabled:!e.disabled&&e.getAttribute('aria-disabled')!=='true'&&!e.closest('[inert]')});
         }else out.truncated=true;
       }
       if((e.scrollHeight>e.clientHeight+2||e.scrollWidth>e.clientWidth+2)&&
          /auto|scroll/.test(cs.overflowX+' '+cs.overflowY)){
         if(out.scroll_regions.length<80)out.scroll_regions.push({rect:b,scroll:[e.scrollLeft,e.scrollTop]});
         else out.truncated=true;
       }
     }
   }
   if(e.closest(excluded))continue;
   const s=getComputedStyle(e);
   if(s.visibility!=='visible'||s.display==='none'||s.opacity==='0')continue;
   if(n.nodeType===3&&n.nodeValue.trim()){
     const r=document.createRange();r.selectNodeContents(n);
     for(const box of r.getClientRects()){
       const b=rect(box);if(!b)continue;
       if(out.text.length>=600){out.truncated=true;break;}
       const peripheral=!!e.closest('nav,header,footer,aside,[role=navigation],[role=banner],[role=contentinfo],[role=tablist],[role=tab],button,[role=button]');
       const semantic=e.closest('main,article,[role=main],p,li,blockquote,h1,h2,h3,h4,h5,h6,[role=heading]');
       let selected=false;
       try{selected=!!selectedRange&&selectedRange.intersectsNode(n);}catch(_){}
       out.text.push({rect:b,text:n.nodeValue.trim().slice(0,240),selected,
         region:peripheral?'peripheral':semantic?'content':'other'});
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
            if key=='text' and ('selected' in row and type(row['selected']) is not bool or 'region' in row and row['region'] not in ('peripheral','content','other')):raise ValueError('Metadados de atenção inválidos.')
            if key=='visual_regions' and row.get('kind') not in ('IMG','CANVAS','SVG','VIDEO','IFRAME','OBJECT','EMBED'):raise ValueError('Tipo inválido.')
    for key,limit in [('controls',80),('scroll_regions',80)]:
        rows=d.get(key,[])
        if not isinstance(rows,list) or len(rows)>limit:raise ValueError('Regiões adicionais inválidas.')
        for row in rows:
            if not isinstance(row,dict) or not _numbers(row.get('rect'),4):raise ValueError('Caixa adicional inválida.')
            x,y,r,b=row['rect']
            if not 0<=x<r<=w+.1 or not 0<=y<b<=h+.1:raise ValueError('Caixa adicional fora do viewport.')
            if key=='controls':
                if row.get('role') not in ('button','link','textbox','searchbox','combobox','checkbox','radio','slider','tab','menuitem') or not isinstance(row.get('name'),str) or len(row['name'])>100 or type(row.get('center_hit')) is not bool or type(row.get('enabled')) is not bool:
                    raise ValueError('Controle inválido.')
            elif not _numbers(row.get('scroll'),2):raise ValueError('Rolagem inválida.')
        d[key]=rows
    return {key:d[key] for key in ('url','viewport','scroll','dpr','visual','text','visual_regions','controls','scroll_regions')}|{'truncated':d.get('truncated') is True}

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
    # A wrapped text node can appear once per line; collapse only identical
    # adjacent fragments with overlapping vertical positions.
    parts=[];last=None
    for r in nearby:
        part=words(r['text'])
        if last and part==last[0] and overlap(last[1],r['rect'])>=.5*min(area(last[1]),area(r['rect'])):continue
        parts.append(part);last=(part,r['rect'])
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


def layout_fingerprint(layout):
    """Exact observed geometry/text identity, not a proof of pixel stability."""
    import hashlib
    return hashlib.sha256(json.dumps(layout,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def snapshot_controls(layout,size):
    from ui_scene_graph import build_scene_graph
    reg='browser_capture_pixels'
    dom=[{'role':r['role'],'name':r['name'],'bbox':pixel_rect(r['rect'],layout,size),
          'state':{'enabled':r['enabled'],'center_hit':r['center_hit'],'offscreen':False},
          'coordinate_space':'browser_capture_pixels','registration_id':reg}
         for r in layout.get('controls',[]) if area(pixel_rect(r['rect'],layout,size))>0]
    graph=build_scene_graph(app={'process_name':'WebView2'},frame={'coordinate_space':'browser_capture_pixels','registration_id':reg},dom=dom)
    return [{'id':e.element_id,'role':e.role,'name':e.name,'rect':e.bbox,
             'enabled':e.evidence[0].state['enabled'],'center_hit':e.evidence[0].state['center_hit'],
             'source':'DOM','action_authorized':False} for e in graph.elements]

def hit_test_sample(result,x,y):
    """Historical screenshot coordinates, never a live pointer or click."""
    if result.get('status') not in ('OBSERVED_SAMPLE','PARTIAL','EMPTY_SAMPLE'):
        return {'status':'UNAVAILABLE','candidates':[],'action_authorized':False}
    if type(x) not in (int,float) or type(y) not in (int,float) or not math.isfinite(x) or not math.isfinite(y) or not 0<=x<result['width'] or not 0<=y<result['height']:
        raise ValueError('Ponto fora da captura.')
    hits=[r for r in result.get('controls',[]) if r['rect'][0]<=x<r['rect'][2] and r['rect'][1]<=y<r['rect'][3]]
    hits.sort(key=lambda r:(not r['center_hit'],area(r['rect'])))
    return {'status':'AMBIGUOUS' if len(hits)>1 else 'CANDIDATE' if hits else 'EMPTY_SAMPLE',
            'candidates':hits[:8],'action_authorized':False,'scope':'HISTORICAL_SNAPSHOT'}

def reusable_fusion(previous,snapshot,layout):
    """Exact same bytes and layout only; no fuzzy cache and no cross-document reuse."""
    if not previous or not snapshot.get('sha256') or previous.get('snapshot_sha')!=snapshot['sha256'] or previous.get('layout_fingerprint')!=layout_fingerprint(layout):
        return None
    old=previous.get('result') or {}
    if old.get('status') not in ('OBSERVED_SAMPLE','EMPTY_SAMPLE'):return None
    return {**old,'capture_id':snapshot['capture_id'],'ocr_calls':0,'ocr_pixels':0,
            'elapsed_ms':0,'reused_exact':True,'original_ocr_calls':old.get('ocr_calls',0)}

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
        'controls':snapshot_controls(layout,size),'scroll_regions_count':len(layout.get('scroll_regions',[])),
        'uia_status':'NOT_INTEGRATED','inference_calls':0,'action_authorized':False,'reused_exact':False}


def fusion_task_stop(payload, *, now=None):
    """Optional internal task limits; never grant acquisition authority."""
    from threading import Event
    if 'task_cancel' not in payload and 'task_deadline' not in payload:
        return None
    cancel,deadline=payload.get('task_cancel'),payload.get('task_deadline')
    if (not isinstance(cancel,Event) or type(deadline) not in (int,float)
            or not math.isfinite(deadline)):
        return 'INVALID_TASK_LIMITS'
    if cancel.is_set():return 'CANCELLED'
    if (time.monotonic() if now is None else now)>=deadline:return 'TIMEOUT'
    return None
