"""Bounded, transient evidence for explicit conversational browser reading."""
import re
import time
import unicodedata


def visible_read_intent(text):
    if not isinstance(text,str) or len(text)>200:
        return False
    normalized=' '.join(''.join(c for c in unicodedata.normalize('NFKD',text.casefold())
        if not unicodedata.combining(c)).split()).rstrip('?.!')
    return bool(re.fullmatch(r'(?:o que (?:esta escrito|esta aparecendo|voce (?:esta vendo|ve)|estou vendo)|oque esta escrito|leia (?:a tela|a pagina|o texto)|(?:me )?diga o que esta escrito)(?: (?:aqui|na tela|na pagina|nesta pagina|nesta aba|no navegador))?',normalized))


def _blocks(rows,source):
    blocks=[];seen=set();total=0
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('text'),str):continue
        text=' '.join(row['text'].split())[:240]
        if not text or text in seen:continue
        if len(blocks)>=18 or total+len(text)>3600:break
        seen.add(text);total+=len(text)
        blocks.append({'id':str(len(blocks)+1),'section':source,'text':text})
    return blocks


def viewport_evidence(layout,url):
    rows=sorted(layout['text'],key=lambda row:(round(row['rect'][1]/8),row['rect'][0]))
    blocks=_blocks(rows,'DOM · viewport')
    return {'status':'OBSERVED' if blocks else 'EMPTY_SAMPLE','source':'DOM_VIEWPORT',
        'title':'Texto da área visível','url':url,'blocks':blocks,'truncated':bool(layout.get('truncated')) or len(rows)>len(blocks)}


def read_active_browser(host,context,budget=None):
    """Explicit read only. Bind every poll to the observed tab and generation."""
    key=context['tab_id']
    expected={'expected_url':context['url'],'expected_generation':context['generation']}
    deadline=min(time.monotonic()+8,budget.deadline_monotonic) if budget is not None else time.monotonic()+8

    def check():
        if budget is not None:budget.check_active()

    def wait():
        if budget is not None:budget.cancellation_event.wait(.12)
        else:time.sleep(.12)

    check()
    start=host.call('visible_read_start',key,{**expected,'authorized':True})
    if not start.get('ok'):return start
    request_id=start.get('request_id')
    if not isinstance(request_id,str):return {'ok':False,'status':'UNAVAILABLE'}
    result={'ok':False,'status':'TIMEOUT'}
    while time.monotonic()<deadline:
        check()
        result=host.call('visible_read_poll',key,{**expected,'request_id':request_id})
        if not result.get('ok') or result.get('status')!='PENDING':break
        wait()
    if result.get('status')=='PENDING':return {'ok':False,'status':'TIMEOUT'}
    if not result.get('ok') or result.get('status')!='EMPTY_SAMPLE':return result
    # No DOM text: request the existing native capture/OCR fusion. Never equate
    # an empty sample, unsupported channel or timeout with an empty page.
    check()
    live=host.call('active_context')
    if any(live.get(k)!=context.get(k) for k in ('tab_id','url','generation','status','scope')) or not live.get('ok'):
        return {'ok':False,'status':'TARGET_CHANGED'}
    fusion=host.call('fuse_viewport',key,{'authorized':True,**expected})
    if not fusion.get('ok'):return {'ok':False,'status':'PERCEPTION_UNAVAILABLE'}
    deadline=min(time.monotonic()+35,budget.deadline_monotonic) if budget is not None else time.monotonic()+35
    while time.monotonic()<deadline:
        check()
        live=host.call('active_context')
        if not live.get('ok') or any(live.get(k)!=context.get(k) for k in ('tab_id','url','generation','status','scope')):
            return {'ok':False,'status':'TARGET_CHANGED'}
        status=host.call('status',key)
        if not status.get('ok'):return {'ok':False,'status':'PERCEPTION_UNAVAILABLE'}
        sample=status.get('fusion') or {}
        if sample.get('status') in ('OBSERVED_SAMPLE','PARTIAL','EMPTY_SAMPLE'):
            blocks=_blocks(sample.get('ocr_rows') or [],'OCR · amostra')
            if blocks:
                return {'ok':True,'status':'OBSERVED','source':'OCR_SAMPLE','title':'Texto da amostra visual',
                    'url':context['url'],'blocks':blocks,'truncated':True}
            return {'ok':True,'status':'EMPTY_SAMPLE','source':'DOM_OCR_SAMPLE','blocks':[]}
        if sample.get('status') in ('TARGET_CHANGED','UNAVAILABLE','INCONCLUSIVE','LAYOUT_CHANGED','TIMEOUT','CANCELLED'):
            return {'ok':False,'status':sample['status']}
        wait()
    return {'ok':False,'status':'TIMEOUT'}
