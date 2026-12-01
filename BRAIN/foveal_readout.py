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


def sample_visible_text(vision, rect, *, revalidate, cancelled=lambda:False, clock=time.monotonic,
                        deadline_seconds=12, max_regions=8, authorized=False):
    if authorized is not True:
        raise PermissionError('EXPLICIT_CAPTURE_AUTHORIZATION_REQUIRED')
    if (len(rect)!=4 or any(type(n) is not int for n in rect) or rect[2]<=rect[0] or rect[3]<=rect[1]
            or type(max_regions) is not int or not 1<=max_regions<=12 or not 0<deadline_seconds<=30):
        raise ValueError('invalid observation bounds')
    left,top,right,bottom=rect
    width,height=right-left,bottom-top
    tw,th=min(640,width),min(180,height)
    # Sample top, center and lower content across the width. Never silently
    # claim the unseen gaps, and never capture beyond the specified rectangle.
    xs=list(dict.fromkeys((left,left+(width-tw)//2,right-tw)))
    ys=list(dict.fromkeys((top,top+(height-th)//2,bottom-th)))
    tiles=[(x,y,x+tw,y+th) for y in ys for x in xs]
    # Center content first, then other regions.
    tiles.sort(key=lambda t: (abs((t[0]+t[2])/2-(left+right)/2)+abs((t[1]+t[3])/2-(top+bottom)/2)))
    deadline=clock()+deadline_seconds
    rows=[];pixels=0;calls=0;seen=set()
    def result(status, *, discard=False):
        return {'status':status,'rows':[] if discard else rows,'pixels':pixels,
                'ocr_calls':calls,'regions':calls,'sampled_only':True,'action_authorized':False}
    for roi in tiles[:max_regions]:
        if cancelled():
            return result('CANCELLED',discard=True)
        if clock()>=deadline:
            return result('PARTIAL' if calls else 'BUDGET_EXHAUSTED')
        if not revalidate():
            return result('TARGET_CHANGED',discard=True)
        try:
            image=vision.capture_screen_region(roi)
            pixels+=image.width*image.height
            if image.size!=(roi[2]-roi[0],roi[3]-roi[1]) or not revalidate():
                return result('TARGET_CHANGED',discard=True)
            calls+=1
            detected=vision.extrair_texto_e_coordenadas(image)
            if not isinstance(detected,list):
                return result('PARTIAL' if rows else 'UNAVAILABLE')
            if cancelled():
                return result('CANCELLED',discard=True)
            if not revalidate():
                return result('TARGET_CHANGED',discard=True)
            for row in detected:
                try:
                    text=row['texto'].strip()
                    x,y,w,h=(row[n] for n in ('x','y','w','h'))
                    conf=row['confianca']
                    if not text or not .65<=conf<=1 or not all(type(n) is int for n in (x,y,w,h)) or not (0<=x<x+w<=tw and 0<=y<y+h<=th):
                        continue
                    key=(roi[0]+x,roi[1]+y,text)
                    if key not in seen and len(rows)<80:
                        seen.add(key);rows.append({'text':text[:240],'x':key[0],'y':key[1],'confidence':conf})
                except (KeyError,TypeError,AttributeError,ValueError):
                    continue
        except Exception:
            return result('PARTIAL' if rows else 'UNAVAILABLE')
    return result('OBSERVED_SAMPLE' if rows else 'EMPTY_SAMPLE')


def format_readout(label,result):
    rows=sorted(result['rows'],key=lambda r:(r['y'],r['x']))
    lines=[f'## Leitura visual — {label}',
           f"Amostra OCR: {result['status']}; {result['regions']} regiões, {result['pixels']} pixels. Não é uma leitura integral nem comprova quais janelas possuem o texto."]
    if rows:
        lines.append('**Texto reconhecido (pode conter erros):**')
        # Indented code block keeps visual text literal, not Markdown commands.
        lines.extend('    '+r['text'].replace('\n',' ').replace('\r',' ') for r in rows)
    else:
        lines.append('Nenhum texto confirmado nesta amostra.')
    return '\n\n'.join(lines)
