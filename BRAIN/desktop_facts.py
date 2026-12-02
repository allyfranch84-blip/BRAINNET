"""Read-only local spatial queries over fresh evidence, no inference or input.

The literal question grammar is a fast query interface, not an action parser
or a catalog of app names. Other formulations can use the semantic translator
and then the same fact executor. Never use an old reply as a live observation.
"""
from own_cursor import fold
from monitor_navigation import monitor_label,resolve_monitor
from situated_desktop_intent import rect,overlap
from app_identity import matching_windows

def app_key(name):
    return ''.join(c for c in fold(name).removesuffix('.exe') if c.isalnum())

def direct_query(text):
    if not isinstance(text,str) or len(text)>180:return None
    words=fold(text).rstrip('?').split()
    # Explicit read-only query contracts, with dynamically resolved entities.
    # Full utterance must match; no verb synonym expansion or motor dispatch.
    if len(words)==6 and words[:2]==['o','que'] and words[2] in ('tem','ha') and words[3:5]==['no','monitor']:
        if words[5].isascii() and words[5].isdigit():
            return {'kind':'monitor','selector':int(words[5])}
        if words[5]=='principal':return {'kind':'monitor','selector':'principal'}
    if len(words)>=5 and words[:2] in (['em','qual'],['em','que']) and words[2:4]==['monitor','esta']:
        entity=' '.join(words[4:])
        if entity.startswith(('o ','a ')):entity=entity[2:]
        if entity and all(c.isalnum() or c in ' ._-' for c in entity):
            return {'kind':'app','entity':entity}
    return None

def answer(query,snapshot,topology):
    def reply(status,message,**extra):
        return {'status':status,'reply':message,'logs':[],'dispatched':False,
                'fact_query':{'kind':query['kind'],'source':'PERCEPTUAL_PRESENT_AND_PROPRIOCEPTION','llm_required_for_lookup':False},**extra}
    state=snapshot.get('channels',{}).get('windows',{}).get('status')
    if topology.get('status')!='OBSERVED' or state not in ('OBSERVED','PARTIAL'):
        return reply('UNAVAILABLE','Ainda não tenho uma observação atual de janelas e monitores. Não vou inferir a localização pelo histórico.')
    monitors=[m for m in topology.get('monitors',[]) if rect(m.get('rect'))]
    if not monitors:return reply('UNAVAILABLE','Geometria atual dos monitores indisponível.')
    windows=[w for w in snapshot.get('windows',[]) if isinstance(w,dict) and w.get('minimized') is False
             and rect(w.get('rect')) and isinstance(w.get('app'),str) and w['app']]
    if query['kind']=='monitor':
        try:monitor=resolve_monitor(monitors,query['selector'])
        except ValueError:return reply('TARGET_REQUIRED','Monitor solicitado não identificado na topologia atual.')
        bounds=rect(monitor['rect'])
        apps=list(dict.fromkeys(w['app'] for w in windows if overlap(rect(w['rect']),bounds)))
        lines=[monitor_label(monitor)+':']
        if apps:lines.append('Janelas observadas nessa região: '+', '.join(apps)+'.')
        else:lines.append('Não encontrei janelas não minimizadas nessa região no inventário atual.')
        lines.append('Esta é a geometria das janelas, não uma leitura de pixels; algumas podem estar encobertas.')
        n=query['selector']
        if type(n) is int:lines.append(f'Para inspecionar o conteúdo visível, use /visao monitor {n}.')
        if state=='PARTIAL':lines.append('Inventário parcial.')
        return reply('OBSERVED' if state=='OBSERVED' else 'PARTIAL','\n'.join(lines))
    key=app_key(query['entity'])
    if not key:return reply('TARGET_REQUIRED','Identidade do aplicativo não confirmada.')
    matches=matching_windows(query['entity'],windows)
    if not matches:return reply('TARGET_REQUIRED','Não localizei uma janela não minimizada de '+query['entity']+' no inventário atual. Isso não prova que o aplicativo esteja fechado.')
    rows=[]
    for w in matches:
        hits=[m for m in monitors if overlap(rect(w['rect']),rect(m['rect']))]
        rows.append({'app':w['app'],'monitors':[m['id'] for m in hits],'labels':[monitor_label(m) for m in hits]})
    labels=list(dict.fromkeys(label for row in rows for label in row['labels']))
    if not labels:return reply('TARGET_REQUIRED','A janela foi identificada, mas sua geometria não coincide com um monitor observado.')
    label=' e '.join(labels)
    message=(f"{matches[0]['app']} está no {label}." if len(labels)==1 else
             f"As janelas observadas de {matches[0]['app']} ocupam {label}.")
    if len(matches)>1:message+=f' {len(matches)} janelas observadas.'
    if any(not row['labels'] for row in rows):message+=' Algumas janelas não puderam ser associadas a uma tela.'
    if state=='PARTIAL':message+=' Inventário parcial.'
    if app_key(matches[0]['app'])!=key:message+=' Identidade associada pelos metadados do executável.'
    message+=' Localização pela geometria; não confirmei o conteúdo nem a oclusão.'
    return reply('OBSERVED' if state=='OBSERVED' else 'PARTIAL',message,window_locations=rows)
