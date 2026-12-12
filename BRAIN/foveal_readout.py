"""Explicit local regional OCR; never actuates, uploads or saves a capture."""
import time
import re


def monitor_rect(snapshot, number):
    channels=snapshot.get('channels',{})
    spatial=channels.get('spatial',{})
    if spatial.get('status')!='OBSERVED':
        return None
    monitors=(spatial.get('value') or {}).get('monitors',[])
    matches=[tuple(m['rect']) for m in monitors if str(m.get('device','')).upper().endswith('DISPLAY'+str(number))]
    return matches[0] if len(matches)==1 else None


def resolve_window(snapshot, name):
    if snapshot.get('channels',{}).get('windows',{}).get('status') not in ('OBSERVED','PARTIAL'):
        return None
    key=name.casefold().removesuffix('.exe')
    rows=[w for w in snapshot.get('windows',[]) if str(w.get('app','')).casefold().removesuffix('.exe')==key
          and w.get('minimized') is False and not w.get('owned')]
    return rows[0] if len(rows)==1 else None


def _overlap(a,b):
    x=max(a[0],b[0]);y=max(a[1],b[1]);r=min(a[2],b[2]);t=min(a[3],b[3])
    return max(0,r-x)*max(0,t-y)


def _area(a):
    return (a[2]-a[0])*(a[3]-a[1])


def _compact(text):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if c.isalnum())


def _same_fragment(a,b):
    # Identical words in different controls are distinct. A partial line can
    # be suppressed only with strong spatial overlap and a tile-edge cut.
    if _overlap(a['rect'],b['rect']) < .65*min(_area(a['rect']),_area(b['rect'])):return False
    x,y=_compact(a['text']),_compact(b['text'])
    if not x or not y:return False
    if x==y:return True
    short,long=(a,b) if len(x)<len(y) else (b,a)
    sx,lx=_compact(short['text']),_compact(long['text'])
    return bool(short['edge_clipped'] and len(sx)>=5 and sx in lx)


def deduplicate_fragments(rows):
    """Keep original observed strings, never synthesize a merged OCR line."""
    ordered=sorted(rows,key=lambda r:(r['edge_clipped'],-len(_compact(r['text'])),-r['confidence']))
    kept=[]
    for row in ordered:
        if not any(_same_fragment(row,other) for other in kept):kept.append(row)
    return sorted(kept,key=lambda r:(r['y'],r['x']))


def _coverage(rects):
    # Exact rectangular union, not sum of overlapping tile areas.
    xs=sorted({x for r in rects for x in (r[0],r[2])})
    total=0
    for a,b in zip(xs,xs[1:]):
        intervals=sorted((r[1],r[3]) for r in rects if r[0]<=a and r[2]>=b)
        end=None;height=0
        for lo,hi in intervals:
            if end is None or lo>=end:height+=hi-lo;end=hi
            elif hi>end:height+=hi-end;end=hi
        total+=(b-a)*height
    return total


def sample_visible_text(vision, rect, *, revalidate, cancelled=lambda:False, clock=time.monotonic,
                        deadline_seconds=12, max_regions=8, authorized=False, preserve_historical=False, on_frame=None, frame_only=False):
    if authorized is not True:
        raise PermissionError('EXPLICIT_CAPTURE_AUTHORIZATION_REQUIRED')
    if (len(rect)!=4 or any(type(n) is not int for n in rect) or rect[2]<=rect[0] or rect[3]<=rect[1]
            or type(max_regions) is not int or not 1<=max_regions<=12 or not 0<deadline_seconds<=30):
        raise ValueError('invalid observation bounds')
    left,top,right,bottom=rect
    width,height=right-left,bottom-top
    # One explicitly authorized monitor/window ROI, never whole virtual desktop.
    # Limit transient frame memory. At most eight OCR calls by default.
    if width*height>8_400_000:
        return {'status':'UNAVAILABLE','reason':'FRAME_AREA_LIMIT','rows':[],'pixels':0,'ocr_pixels':0,
                'ocr_calls':0,'regions':0,'frame_count':0,'coverage_percent':0.0,'sampled_only':True,'action_authorized':False}
    tw,th=min(960,width),min(400,height)
    xs=list(dict.fromkeys((left,left+(width-tw)//2,right-tw)))
    ys=list(dict.fromkeys((top,top+(height-th)//2,bottom-th)))
    tiles=[(x,y,x+tw,y+th) for y in ys for x in xs]
    tiles.sort(key=lambda t: (abs((t[0]+t[2])/2-(left+right)/2)+abs((t[1]+t[3])/2-(top+bottom)/2)))
    deadline=clock()+deadline_seconds
    rows=[];pixels=0;ocr_pixels=0;calls=0;frame_count=0;processed=[]
    def result(status, *, discard=False,reason=None):
        unique=[] if discard else deduplicate_fragments(rows)
        usable=unique[:80]
        return {'status':status,'rows':usable,'pixels':pixels,'ocr_pixels':ocr_pixels,
                'ocr_calls':calls,'regions':len(processed),'frame_count':frame_count,
                'coverage_percent':round(100*_coverage(processed)/(width*height),1),
                'duplicates_suppressed':0 if discard else len(rows)-len(unique),
                'rows_truncated':len(unique)>80 or len(rows)>=240,
                'sampled_only':True,'action_authorized':False,
                **({'reason':reason} if reason else {})}
    if cancelled():return result('CANCELLED',discard=True)
    if not revalidate():return result('TARGET_CHANGED',discard=True,reason='BEFORE_CAPTURE')
    if clock()>=deadline:return result('BUDGET_EXHAUSTED')
    try:
        frame=vision.capture_screen_region(rect)
        pixels=frame.width*frame.height;frame_count=1
        if frame.size!=(width,height) or not revalidate():
            return result('TARGET_CHANGED',discard=True,reason='CAPTURE_CONTEXT_CHANGED')
    except Exception:
        return result('UNAVAILABLE',reason='CAPTURE_FAILED')
    if cancelled():return result('CANCELLED',discard=True)
    if clock()>=deadline:return result('BUDGET_EXHAUSTED',discard=True)
    if on_frame is not None:
        # Only the already validated, explicitly requested frame; never a new capture.
        feature_ready=on_frame(frame)
        if cancelled():return result('CANCELLED',discard=True)
        if not revalidate():return result('TARGET_CHANGED',discard=True,reason='CONTEXT_CHANGED_AFTER_FEATURES')
        if clock()>=deadline:return result('BUDGET_EXHAUSTED',discard=True)
        if frame_only is True and feature_ready is True:
            return result('FRAME_OBSERVED',reason='FEATURE_MAP_WITHOUT_OCR')
    # Crop from the same transient pixels. No new screenshots during OCR.
    def changed():
        if preserve_historical is True and rows:
            return result('HISTORICAL_SAMPLE',reason='CONTEXT_CHANGED_AFTER_CAPTURE')
        return result('TARGET_CHANGED',discard=True,reason='CONTEXT_CHANGED_DURING_OCR')
    def expired():
        # Never admit a late tile. Previously completed, still valid rows are
        # read-only partial evidence; revocation always wins.
        if cancelled():return result('CANCELLED',discard=True)
        if not revalidate():return changed()
        if rows:return result('PARTIAL',reason='OCR_DEADLINE')
        return result('BUDGET_EXHAUSTED',discard=True)

    for roi in tiles[:max_regions]:
        if cancelled():return result('CANCELLED',discard=True)
        if clock()>=deadline:return expired()
        if not revalidate():return changed()
        try:
            image=frame.crop((roi[0]-left,roi[1]-top,roi[2]-left,roi[3]-top))
            calls+=1;ocr_pixels+=image.width*image.height
            detected=vision.extrair_texto_e_coordenadas(image)
            if cancelled():return result('CANCELLED',discard=True)
            if not revalidate():return changed()
            if clock()>=deadline:return expired()
            if not isinstance(detected,list):return result('PARTIAL' if rows else 'UNAVAILABLE')
            processed.append(roi)
            for row in detected:
                try:
                    text=row['texto'].strip()
                    x,y,w,h=(row[n] for n in ('x','y','w','h'))
                    conf=row['confianca']
                    if not text or not .65<=conf<=1 or not all(type(n) is int for n in (x,y,w,h)) or not (0<=x<x+w<=tw and 0<=y<y+h<=th):
                        continue
                    if len(rows)>=240:break
                    box=(roi[0]+x,roi[1]+y,roi[0]+x+w,roi[1]+y+h)
                    edge=(x<=3 and roi[0]>left or x+w>=tw-3 and roi[2]<right)
                    rows.append({'text':text[:240],'x':box[0],'y':box[1],'rect':box,'confidence':conf,
                                 'edge_clipped':bool(edge)})
                except (KeyError,TypeError,AttributeError,ValueError):continue
        except Exception:
            if cancelled():return result('CANCELLED',discard=True)
            if clock()>=deadline:return expired()
            if not revalidate():return changed()
            return result('PARTIAL' if rows else 'UNAVAILABLE')
    if cancelled():return result('CANCELLED',discard=True)
    if clock()>=deadline:return expired()
    return result('OBSERVED_SAMPLE' if rows else 'EMPTY_SAMPLE')


def screen_evidence(sample):
    """Transient OCR blocks for the existing read-only semantic interpreter."""
    if not isinstance(sample,dict) or sample.get('status') not in ('OBSERVED_SAMPLE','PARTIAL'):return None
    rows=sample.get('rows')
    if not isinstance(rows,list) or not rows:return None
    blocks=[];size=0
    for row in rows[:80]:
        text=row.get('text') if isinstance(row,dict) else None
        if not isinstance(text,str) or not text.strip():continue
        text=text[:240]
        if len(blocks)>=24 or size+len(text)>2400:continue
        blocks.append({'id':str(len(blocks)+1),'text':text,'region':'other',
                       'section':'OCR · quadro único','rect':row.get('rect')})
        size+=len(text)
    if not blocks:return None
    return {'source':'OCR_MONITOR','blocks':blocks,'sampled_only':True,
            'window_attribution_verified':False,'action_authorized':False}


def format_readout(label,result):
    rows=sorted(result['rows'],key=lambda r:(r['y'],r['x']))
    lines=[f'## Leitura visual — {label}',
           f"Amostra OCR: {result['status']}; {result['regions']} regiões de um quadro; {result['pixels']} pixels capturados, {result.get('ocr_pixels',0)} processados por OCR. Cobertura amostrada: {result.get('coverage_percent',0)}%. Não é uma leitura integral nem comprova quais janelas possuem o texto."]
    if result.get('reason'):lines.append('Diagnóstico: '+result['reason']+'.')
    if result['status']=='FRAME_OBSERVED':lines.append('Quadro validado para abstração de pixels; OCR não solicitado nesta etapa.')
    if result['status']=='HISTORICAL_SAMPLE':lines.append('O foco ou contexto mudou após a captura. Estes fragmentos pertencem ao quadro anterior; não descrevem a tela atual nem autorizam qualquer gesto.')
    if result.get('duplicates_suppressed'):lines.append('Fragmentos coincidentes na mesma região suprimidos: '+str(result['duplicates_suppressed'])+'.')
    if result.get('rows_truncated'):lines.append('Limite de fragmentos atingido; a listagem é parcial.')
    if rows:
        lines.append('**Texto reconhecido (pode conter erros):**')
        # Indented code block keeps visual text literal, not Markdown commands.
        lines.extend('    '+r['text'].replace('\n',' ').replace('\r',' ') for r in rows)
    else:
        lines.append('Nenhum texto confirmado nesta amostra.')
    return '\n\n'.join(lines)
